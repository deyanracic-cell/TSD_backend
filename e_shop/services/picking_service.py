import logging

from decimal import Decimal
from typing import List, Union

from constance import config

from common.api1c.barcodeinfo_cache_service import BarcodeInfoCacheService
from e_shop.exceptions import EShopException
from e_shop.models import (
    Order,
    OrderBox,
    OrderSourceTypes,
    OrderStatus,
    OrderWare,
    Picking,
    SiteInfo,
    Ware,
    Box,
    WarePicking,
    WarePickingMark,
    ORDER_SOURCE_MARKETPLACE,
)
from e_shop.services import setmark_service, ware_service
from e_shop.tasks import (
    send_picked_marketplace_order_to_kafka,
    send_picked_order_to_kafka,
)

logger = logging.getLogger(__name__)


def get_ware_order_limit_excess(ware: OrderWare) -> Decimal:
    """Определяет для товара допустимое превышение количества при отборке.

    Args:
        ware (OrderWare): товар заказа, для которого определяется лимит.

    Raises:
        EShopException: ошибка получения данных товара из 1С.

    Returns:
        Decimal: допустимое превышение количества товара при отборке.
    """
    barcode_info = BarcodeInfoCacheService.get(ware.ware.code)
    if not barcode_info or "data" not in barcode_info:
        logger.error(f"Не удалось получить данные товара ({ware.ware.code}) из 1С.")
        raise EShopException(
            f"Не удалось получить данные товара ({ware.ware.code}) из 1С."
        )

    is_weighted = barcode_info["data"].get("weightbarcode", False)
    if is_weighted:
        return config.ESHOP_MAX_WEIGHT_EXCESS

    return config.ESHOP_MAX_COUNT_EXCESS


def is_ware_order_limit_exceeded(ware: OrderWare) -> bool:
    """Проверяет количество отобранного товара заказа на превышение допустимого лимита отборки.
    Для весового товара допустимый размер превышения задается в константе ESHOP_MAX_WEIGHT_EXCESS.
    Для остальных товаров превышение недопустимо.

    Args:
        ware (OrderWare): проверяемый товар.

    Returns:
        bool: True, если ограничение превышено, False, если ограничение не првышено.
    """
    max_excess = get_ware_order_limit_excess(ware)

    return (ware.order - ware.quantity) > max_excess


def is_valid_order_ware_status(status: int) -> bool:
    """Определяет, является ли заданный статус действительным статусом товара заказа.

    Args:
        status (int): Статус, который проверяем.

    Returns:
        bool: True, если статус является действительным статусом товара заказа, и False в противном случае.
    """
    statuses_code = [x[0] for x in OrderWare.status_choice]
    return int(status) in statuses_code


def get_or_create_site_info(site: dict) -> Union[SiteInfo, None]:
    if site:
        return SiteInfo.objects.get_or_create_by_barcode(
            site.get("barcode"), site.get("name")
        )
    return None


def get_order_ware(order: Order, ware_code: str) -> OrderWare:
    try:
        return [x for x in order.order_wares if x.ware.code == str(ware_code)][0]
    except IndexError:
        raise EShopException(
            f"Товар с кодом {ware_code}, отсутвует в заказе {order.number}"
        )


def validate_ware_price(order_ware: OrderWare) -> None:
    """Проверяет, что цена товара не равна 0 или меньше.

    Args:
        order_ware (OrderWare): Товар заказа для проверки.

    Raises:
        EShopException: Если цена товара 0 руб. или меньше.
    """
    if order_ware.price <= 0:
        raise EShopException(
            "Цена товара 0 руб. или меньше, пробейте другой товар или проверьте корректность штрихкода"
        )


def validate_ware_for_picking(order: Order, ware: Ware) -> None:
    if ware.is_deleted:
        raise EShopException(f"Товар {ware} удален и не может быть добавлен в отборку.")

    if not order.self_delivery and ware.sales_restriction_18:
        raise EShopException(
            f"Товар {ware} нельзя добавлять в доставку (ограничение 18+)."
        )


def get_order_box_by_barcode(order: Order, box_barcode: str) -> Box:
    try:
        order_box = [x for x in order.boxes if x.box.barcode == box_barcode][0]
        return order_box.box
    except IndexError:
        raise EShopException(
            message=f"Не удалось найти коробку {box_barcode} в отборке заказа #{order.number}"
        )


def perform_ware_replacement(
    picking: Picking,
    order: Order,
    replace_ware: Ware,
    replacement_ware: Ware,
    quantity: Decimal,
) -> None:
    replace_order_ware = order.find_order_ware(replace_ware)
    if not replace_order_ware:
        raise EShopException(f"Заменяемый товар отсутствует в заказе ({replace_ware}).")

    replacement_ware_picking = replace_order_ware.get_ware_picking_or_none_by_ware(
        replacement_ware
    )
    if not replacement_ware_picking:
        order_box: OrderBox = order.get_boxes_by_picking(picking).pop()
        replacement_ware_picking = WarePicking(
            ware=replacement_ware, quantity=0, box=order_box.box
        )
        replace_order_ware.ware_pickings.append(replacement_ware_picking)

    # Пересчет кол-ва отобранного товара.
    replacement_ware_picking.quantity += quantity
    replace_order_ware.update_order_sum()
    replace_order_ware.update_status()

    if is_ware_order_limit_exceeded(replace_order_ware):
        needed_quantity = replace_order_ware.quantity - (
            replace_order_ware.order - quantity
        )
        needed_quantity = max(0, needed_quantity)
        raise EShopException(
            f"Превышено допустимое количество товара. Требуется добавить: {needed_quantity}, а добавляете {quantity}."
        )

    order.save()


def get_active_picking_by_user_id(user_id: int) -> Picking:
    picking = (
        Picking.objects.filter(user_id=user_id, active=True)
        .order_by("-datetime")
        .first()
    )
    return picking


def get_completed_orders(picking: Picking) -> List[Order]:
    """
    Возвращает список заказов, которые необходимо закрыть при завершении отборки.
    Это заказы для которых отборка является последней активной отборкой.
    """
    completed_orders = []
    for order in picking.orders:
        active_pickings = order.get_active_pickings()
        if len(active_pickings) == 1 and picking in active_pickings:
            completed_orders.append(order)

    return completed_orders


def close_picking(picking: Picking) -> None:
    if not picking.active:
        raise EShopException(f"Отборка ({picking}) уже завершена.")

    comleted_orders = get_completed_orders(picking)
    for order in comleted_orders:
        for order_ware in order.order_wares:
            if order_ware.status == OrderWare.NOT_SELECTED:
                order_ware.status = OrderWare.NOT_FOUND

        order._complete = True
        order.status = OrderStatus.DELIVERY_PREPARE
        if order.source_type in (
            OrderSourceTypes.OLDSHOP,
            OrderSourceTypes.YANDEX_EATS,
            OrderSourceTypes.KUPER,
        ):
            order.status = OrderStatus.DELIVERY_WAIT
            order.assembled = True

        order.save()

    picking.modify(active=False, status="DONE")

    send_picked_orders_result_to_kafka(picking)


def add_picking_ware(
    picking: Picking,
    order: Order,
    box_barcode: str,
    ware_code: str,
    ware_barcode: str,
    quantity: Decimal,
) -> OrderWare:
    """Устанавливает отобранное кол-вое товаров в заказе привязанном к отборке."""

    if not picking.contains_order(order):
        raise EShopException(
            message=f"Заказ #{order.number} отсутсвует в отборке {picking}"
        )

    order_ware = get_order_ware(order, ware_code)
    validate_ware_for_picking(order, order_ware.ware)
    validate_ware_price(order_ware)
    order_ware.order += quantity

    quantity_limit_excess = get_ware_order_limit_excess(order_ware)
    quantity_excess = order_ware.order - order_ware.quantity

    if (order_ware.order > order_ware.quantity) and (
        quantity_excess > quantity_limit_excess
    ):
        quantity_needed = order_ware.quantity - order_ware.order + quantity
        quantity_max = quantity_needed + quantity_limit_excess
        raise EShopException(
            f"Отобрано слишком много. \
            Добавляете {quantity:.3}, требуется {quantity_needed:.3} (максимум: {quantity_max:.3}).\
            Товар: {order_ware.ware}"
        )

    order_ware.barcode = ware_barcode

    box = get_order_box_by_barcode(order, box_barcode)

    # Добавляем или обновляем количество отобранного товара с указанием коробки отбора
    ware_picking = order_ware.ware_pickings.filter(
        ware=order_ware.ware, box=box, site_info=None
    ).first()
    ware_picking = ware_picking or order_ware.ware_pickings.create(
        ware=order_ware.ware, site_info=None, box=box
    )
    ware_picking.quantity = (
        ware_picking.quantity + quantity if ware_picking.quantity else quantity
    )

    order_ware.update_status()
    order.save()

    return order_ware


def add_picking_ware_with_mark(picking: Picking, order: Order, data: dict) -> OrderWare:
    """Добавляет маркируемый товар в отборку.

    Args:
        picking (Picking): задание отборки.
        order (Order): заказ отборки, по которому добавляется марка.
        data (dict): данные маркируемого товара.

    Raises:
        EShopException: ошибка обработки маркируемого товара.

    Returns:
        OrderWare: обновленные данные по товару после добавления марки.
    """

    quantity = Decimal(data["quantity"])
    order_ware = picking.get_order_ware(order, data["ware_code"])
    validate_ware_for_picking(order, order_ware.ware)
    validate_ware_price(order_ware)
    order_ware.order += quantity

    quantity_limit_excess = get_ware_order_limit_excess(order_ware)
    quantity_excess = order_ware.order - order_ware.quantity

    if (order_ware.order > order_ware.quantity) and (
        quantity_excess > quantity_limit_excess
    ):
        quantity_needed = order_ware.quantity - order_ware.order + quantity
        quantity_max = quantity_needed + quantity_limit_excess
        raise EShopException(
            f"Отобрано слишком много товара. Добавляете {quantity:.3}, требуется {quantity_needed:.3} (максимум: {quantity_max:.3})"
        )

    mark, mark_type = data["mark"], data["mark_type"]
    if order.is_added_mark(mark):
        raise EShopException(message="Товар с этой маркой уже присутствует в заказе.")

    setmark_service.reserve_mark_by_order_in_setmark(str(order.number), mark, mark_type)

    box = get_order_box_by_barcode(order, data["box_barcode"])

    ware_picking = order_ware.ware_pickings.filter(
        box=box, ware=order_ware.ware
    ).first()
    if not ware_picking:
        ware_picking = order_ware.ware_pickings.create(
            box=box, ware=order_ware.ware, barcode=order_ware.barcode
        )
    ware_picking.quantity += quantity
    ware_picking.marks.append(
        WarePickingMark(mark=mark, mark_type=mark_type, quantity=quantity)
    )

    order_ware.update_status()
    order.save()

    return order_ware


def add_picking_ware_replace(
    picking: Picking,
    order: Order,
    box_barcode: str,
    ware_data: dict,
    replace_ware_data: dict,
    quantity: Decimal,
) -> OrderWare:
    """Выполняет замену товара в отборке."""
    if not picking.contains_order(order):
        raise EShopException(
            message=f"Заказ #{order.number} отсутсвует в отборке {picking}"
        )

    order_ware = get_order_ware(order, ware_data["code"])
    replace_ware = ware_service.update_or_create_ware(replace_ware_data["code"])

    if replace_ware:
        validate_ware_for_picking(order, replace_ware)
        check_replace_ware_is_valid_analog(order_ware, replace_ware)

    order_ware.order += quantity

    quantity_limit_excess = get_ware_order_limit_excess(order_ware)
    quantity_excess = order_ware.order - order_ware.quantity

    if (order_ware.order > order_ware.quantity) and (
        quantity_excess > quantity_limit_excess
    ):
        quantity_needed = order_ware.quantity - order_ware.order + quantity
        quantity_max = quantity_needed + quantity_limit_excess
        raise EShopException(
            f"Отобрано слишком много товара. Добавляете {quantity:.3}, требуется {quantity_needed:.3} (максимум: {quantity_max:.3})"
        )

    # Ищем позицию замены в отобранных товарах, при отсутствии создаем.
    box = get_order_box_by_barcode(order, box_barcode)
    ware_picking = order_ware.ware_pickings.filter(box=box, ware=replace_ware).first()
    if not ware_picking:
        ware_picking = order_ware.ware_pickings.create(
            box=box,
            ware=replace_ware,
            barcode=replace_ware_data["barcode"],
        )

    ware_picking.quantity = ware_picking.quantity + quantity

    order_ware.update_status()
    order.save()
    return order_ware


def check_replace_ware_is_valid_analog(
    ware_order: OrderWare, ware_replace: Ware
) -> None:
    """Проверяет, что товар замены является допустимым аналогом товара заказа."""
    if not ware_order.is_valid_replacement(ware_replace):
        raise EShopException(
            f"{ware_replace} не является допустимым аналогом товара {ware_order.ware}"
        )


def add_picking_ware_replace_with_mark(
    picking: Picking, order: Order, data: dict
) -> OrderWare:
    """
    Добавляет замену маркируемого товара в отборку.

    Args:
        picking (Picking): Объект отборки.
        order (Order): Объект заказа.
        data (dict): Информация о товаре, замене и маркировке.

    Returns:
        OrderWare: Объект отобранного товара.

    Raises:
        EShopException: Если количество отобранного товара превышает допустимый лимит
                       или товар с указанной маркой уже добавлен в отборку.
    """
    quantity = Decimal(data["quantity"])
    order_ware = picking.get_order_ware(order, data["ware_code"])
    replace_ware = ware_service.update_or_create_ware(data["replace_ware_code"])

    if replace_ware:
        validate_ware_for_picking(order, replace_ware)
        check_replace_ware_is_valid_analog(order_ware, replace_ware)

    order_ware.order += quantity

    quantity_limit_excess = get_ware_order_limit_excess(order_ware)
    quantity_excess = order_ware.order - order_ware.quantity

    if (order_ware.order > order_ware.quantity) and (
        quantity_excess > quantity_limit_excess
    ):
        quantity_needed = order_ware.quantity - order_ware.order + quantity
        quantity_max = quantity_needed + quantity_limit_excess
        raise EShopException(
            f"Отобрано слишком много товара. Добавляете {quantity:.3}, требуется {quantity_needed:.3} (максимум: {quantity_max:.3})"
        )

    mark, mark_type = data["mark"], data["mark_type"]
    if order.is_added_mark(mark):
        raise EShopException(message="Товар с этой маркой уже присутствует в заказе.")

    box = get_order_box_by_barcode(order, data["box_barcode"])

    setmark_service.reserve_mark_by_order_in_setmark(str(order.number), mark, mark_type)

    ware_picking = order_ware.ware_pickings.filter(box=box, ware=replace_ware).first()
    if not ware_picking:
        ware_picking = order_ware.ware_pickings.create(box=box, ware=replace_ware)
    ware_picking.quantity += quantity
    ware_picking.marks.append(
        WarePickingMark(mark=mark, mark_type=mark_type, quantity=quantity)
    )

    order_ware.update_status()
    order.save()

    return order_ware


def reset_picking_ware(picking: Picking, order: Order, ware: Ware) -> OrderWare:
    """Сбрасывает данные отборки по указанному товару заказа."""
    if not picking.contains_order(order):
        raise EShopException(f"Заказ #{order.number} отсутсвует в отборке {picking}")

    order_ware = order.order_wares.filter(ware=ware).first()
    if not order_ware:
        raise EShopException(f"Товар ({ware}) отсутствует в заказе #{order.number}")

    order_ware.ware_pickings = []
    order_ware.order = 0
    order_ware.status = OrderWare.NOT_SELECTED
    order.save()

    return order_ware


def send_picked_orders_result_to_kafka(picking: Picking) -> None:
    """Выгружает результат отборки в кафку."""
    for order in picking.orders:
        if (
            order.source_type == OrderSourceTypes.SHOP
            and order.status == OrderStatus.DELIVERY_PREPARE
        ):
            send_picked_order_to_kafka.delay(str(order.pk))
        elif (
            order.source_type in ORDER_SOURCE_MARKETPLACE
            and order.status == OrderStatus.DELIVERY_WAIT
        ):
            send_picked_marketplace_order_to_kafka.delay(str(order.pk))
        logger.warning(
            f"Не удалось отправить результаты отборки в кафку. Заказ: {order.number}"
        )


def check_parallel_picking_for_order(order: Order) -> None:
    if config.ESHOP_PARALLEL_PICKING_ENABLE:
        return

    order_pickings = order.get_pickings()
    if len(order_pickings) > 0:
        first_picking = order_pickings[0]
        raise EShopException(
            f"Параллельная отборка запрещена! Заказ #{order.number} уже отбирается (отборка: {first_picking.pk})."
        )
