from itertools import chain

from e_shop.exceptions import EShopException
from e_shop.models import Order, WarePicking, Ware, OrderWare, WarePickingMark
from e_shop.order_editing.dto import EditingWare
from e_shop.order_editing.models import OrderEditing
from e_shop.services import setmark_service
from e_shop.tasks import send_picked_order_to_kafka
from common.setmark.setmark import ProductTypeHMS


def get_or_create_order_editing(**kwargs) -> OrderEditing:
    editing = OrderEditing.objects.filter(active=True, **kwargs).first()
    if not editing:
        editing = OrderEditing(**kwargs)
        editing.save(**kwargs)

    return editing


def confirm_order_editing(order_editing: OrderEditing):
    order = order_editing.order
    order_editing.end()
    send_picked_order_to_kafka.delay(str(order.pk))


def cancel_order_editing(order_editing: OrderEditing):
    order_editing.reset()


def change_ware(order: Order, editing_ware: EditingWare) -> None:
    ware = Ware.objects.get_by_code(editing_ware.ware_code)

    if not ware:
        raise EShopException(f"Товар с кодом {editing_ware.ware_code} не найден.")

    order_ware = _get_or_create_order_ware(order, ware)
    picking_ware = _get_or_create_picking_ware(order_ware, ware)

    if picking_ware.quantity + editing_ware.quantity < 0:
        raise EShopException("Нельзя убрать товара, больше чем в заказе")

    order_ware.quantity += editing_ware.quantity
    picking_ware.quantity += editing_ware.quantity

    if editing_ware.mark:
        mark, mark_type = editing_ware.mark, editing_ware.mark_type
        if editing_ware.quantity > 0:
            if order.is_added_mark(editing_ware.mark):
                raise EShopException(
                    message="Товар с этой маркой уже присутствует в заказе."
                )
            try:
                mark_type_hms = ProductTypeHMS(mark_type)
            except ValueError as exc:
                raise EShopException(
                    message=f"Неизвестный тип маркировки: {mark_type}"
                ) from exc
            setmark_service.reserve_mark_by_order_in_setmark(
                order.number, mark, mark_type_hms
            )
            picking_ware.marks.append(
                WarePickingMark(
                    mark=mark, mark_type=mark_type, quantity=editing_ware.quantity
                )
            )
        else:
            if mark not in [ware_mark.mark for ware_mark in picking_ware.marks]:
                raise EShopException(message="Товара с этой маркой нет в заказе.")
            ware_mark = next(
                (
                    ware_mark
                    for ware_mark in picking_ware.marks
                    if ware_mark.mark == mark
                ),
                None,
            )
            picking_ware.marks.remove(ware_mark)

            order_marks = list(
                chain.from_iterable([ware.marks for ware in order.order_wares])
            )
            setmark_service.set_reserve_mark_by_order_in_setmark(
                order.number, order_marks
            )

    if picking_ware.quantity == 0:
        order_ware.ware_pickings.remove(picking_ware)

    order.save()


def _get_or_create_order_ware(order: Order, ware: Ware) -> OrderWare:
    try:
        return [
            order_ware
            for order_ware in order.order_wares
            if ware in [ware_picking.ware for ware_picking in order_ware.ware_pickings]
            or ware.code == order_ware.ware.code
        ][0]
    except IndexError:
        order_ware = OrderWare(
            ware=ware, measure=ware.measure, ware_pickings=[], status=1
        )
        order.order_wares.append(order_ware)
        return order_ware


def _get_or_create_picking_ware(order_ware: OrderWare, ware: Ware) -> WarePicking:
    try:
        return [
            picking_ware
            for picking_ware in order_ware.ware_pickings
            if picking_ware.ware == ware
        ][0]
    except IndexError:
        picking_ware = WarePicking(
            ware=ware,
        )
        order_ware.ware_pickings.append(picking_ware)
        return picking_ware
