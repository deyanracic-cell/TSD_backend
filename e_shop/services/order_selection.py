import logging
from decimal import Decimal
from typing import Optional

from constance import config

from e_shop.api_1c import API1CESHOP
from e_shop.exceptions import EShopException
from e_shop.models import Order, OrderWare, Ware, WarePicking, ORDER_SOURCE_MARKETPLACE
from e_shop.services import ware_service

logger = logging.getLogger(__name__)


def add_delivery_service_to_order(order: Order):
    """Добавляет услугу доставки в заказ.

    Args:
        order (Order): Заказ, в который необходимо добавить услугу доставки.

    Raises:
        EShopException: в случае невозможности добавить услугу в заказ.
    """
    if order.source_type in ORDER_SOURCE_MARKETPLACE:
        source = order.source_type.value if order.source_type else None
        logger.info(
            f"Услуга доставки не добавлена в заказ #{order.number}, т.к. это заказ агрегатора (source_type={source})."
        )
        return

    if order.self_delivery:
        logger.info(
            f"У заказа #{order.order_id} установлен признак самовывоза, добавление услуги доставки пропущено."
        )
        return

    if not config.ESHOP_DELIVERY_BARCODE:
        logger.warning(
            f"Услуга доставки не добавлена в заказ #{order.order_id}, т.к. не настроена константа ESHOP_DELIVERY_BARCODE"
        )
        return

    ware_code = _get_ware_code_by_barcode_from_api1c_or_none(
        config.ESHOP_DELIVERY_BARCODE
    )
    if not ware_code:
        logger.error(
            f"Не удалось из 1С HMS получить информацию об услуге доставки по штрихкоду: {config.ESHOP_DELIVERY_BARCODE}"
        )
        raise EShopException(
            f"Ошибка получения данных об услуге доставки из 1С HMS по штрихкоду: {config.ESHOP_DELIVERY_BARCODE}."
        )

    ware = ware_service.update_or_create_ware(ware_code, config.ESHOP_DELIVERY_BARCODE)
    if not ware:
        raise EShopException(
            f"В базе отсутствуют данные о балансе услуги доставки (код: {ware_code})."
        )

    _add_service_ware_to_order_box(
        order, ware, config.ESHOP_DELIVERY_BARCODE, order.delivery_price
    )


def add_picking_service_to_order(order: Order) -> None:
    """
    Добавляет услугу набора товаров в заказ.

    Args:
        order (Order): Заказ, к которому нужно добавить услугу набора товаров.

    Returns:
        None
    """
    if order.source_type in ORDER_SOURCE_MARKETPLACE:
        source = order.source_type.value if order.source_type else None
        logger.info(
            f"Услуга набора товаров не добавлена в заказ #{order.order_id}, т.к. это заказ агрегатора (source_type={source})."
        )
        return

    if not config.ESHOP_PACKING_BARCODE:
        logger.warning(
            f"Услуга набора товаров не добавлена в заказ #{order.order_id}, т.к. не настроена константа ESHOP_PACKING_BARCODE"
        )
        return

    ware = _update_or_create_picking_service_ware()
    _add_service_ware_to_order_box(
        order, ware, config.ESHOP_PACKING_BARCODE, order.service_price
    )


def _update_or_create_picking_service_ware() -> Ware:
    """
    Обновляет или создает запись о товаре услуги набора заказа.

    Returns:
        Ware: Объект товара (услуги набора заказа) после обновления или создания записи.
    """

    ware_code = _get_ware_code_by_barcode_from_api1c_or_none(
        config.ESHOP_PACKING_BARCODE
    )
    if not ware_code:
        logger.error(
            f"Не удалось из 1С HMS получить информацию о наборе заказа по штрихкоду: {config.ESHOP_PACKING_BARCODE}"
        )
        raise EShopException(
            f"Ошибка получения данных услуги набора заказа из 1С HMS по штрихкоду: {config.ESHOP_PACKING_BARCODE}."
        )

    ware = ware_service.update_or_create_ware(ware_code, config.ESHOP_PACKING_BARCODE)
    if not ware:
        raise EShopException(
            f"В базе отсутствуют данные о балансе услуги набора заказа (код: {ware_code})."
        )

    return ware


def _get_ware_code_by_barcode_from_api1c_or_none(barcode: str) -> Optional[str]:
    """Получает код товара на основе штрих-кода из системы 1C HMS или возвращает None, если товар не найден.

    Args:
        barcode (str): Штрих-код товара.

    Returns:
        str or None: Код товара, полученный из системы 1C HMS, или None, если код не найден.
    """
    info = API1CESHOP.get_barcodeinfo(barcode)
    if not info or info.get("barcodetype") != "WARES":
        return None

    return info["data"]["code"]


def _add_service_ware_to_order_box(
    order: Order, ware: Ware, ware_barcode: str, ware_price: Decimal
):
    """Добавляет товар услуги в коробку заказа.

    Args:
        order (Order): Заказ, в который добавляется услуга.
        ware (Ware): Товар услуги которая добавляется в заказ.
        ware_barcode (str): Штрихкод товара услуги.
        ware_price (Decimal): цена сборки.
    """
    if order.is_ware_present(ware):
        logger.info(f"Услуга уже добавлен в заказ ({ware.name} - {ware.code})")
        return

    if not order.boxes:
        logger.error(
            f"Невозможно добавить товар услугу в заказ (({ware.name} - {ware.code})). К отборке заказа не привязана коробка."
        )
        raise EShopException(
            "Невозможно добавить услугу ({ware.name} - {ware.code}), к заказу не привязана коробка!"
        )

    _add_ware_with_price_to_order(order, ware, ware_price, ware_barcode)
    logger.info(
        f"В заказ #{order.order_id} добавлена услуга ({ware.name} - {ware.code})."
    )


def _add_ware_with_price_to_order(
    order: Order, ware: Ware, ware_price: Decimal, ware_barcode: str
) -> None:
    """Добавляет в заказ товар с указанной ценой. Товар считается целиком отобранным.

    Args:
        order (Order): Заказ, в который добавляется товар.
        ware (Ware): Товар, который добавляется в заказ.
        ware_price (Decimal): Цена товара.
    """
    first_box = order.boxes[0].box
    ware_pickings = [WarePicking(ware=ware, quantity=1, box=first_box)]
    order.order_wares.append(
        OrderWare(
            ware=ware,
            price=ware_price,
            required=False,
            barcode=ware_barcode,
            quantity=1,
            order=1,
            status=1,
            ware_pickings=ware_pickings,
        )
    )
