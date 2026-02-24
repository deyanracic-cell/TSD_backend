from decimal import Decimal
from typing import Union

from e_shop.exceptions import EShopException
from e_shop.models import Order, Ware
from e_shop.order_returns.models import OrderReturn, OrderReturnStatus
from e_shop.order_writeoffs.models import OrderWriteOff, OrderWriteOffStatus
from hms_auth.models import HMSUser


class OrderWriteOffService:
    @staticmethod
    def create(order_return: OrderReturn, user: HMSUser) -> OrderWriteOff:
        if order_return.order_write_off is not None:
            raise EShopException(
                f"Нельзя создать Акт списания, т.к. уже существует активный frn (id={order_return.order_write_off.pk})"
            )

        order_write_off = OrderWriteOff(
            order_return=order_return,
            user=user,
            status=OrderWriteOffStatus.IN_WORK,
        )
        order_write_off.save()

        order_write_off = OrderWriteOffService.add_returned_items(
            order_return, order_write_off
        )
        order_return.order_write_off = order_write_off
        order_return.save()
        return order_write_off

    @staticmethod
    def get_active_order_write_off_by_order_or_none(
        order: Order,
    ) -> Union[OrderWriteOff, None]:
        active_statuses = (
            OrderWriteOffStatus.AVAILABLE,
            OrderWriteOffStatus.ERROR,
            OrderWriteOffStatus.PROCESSING,
            OrderWriteOffStatus.IN_WORK,
        )
        return (
            OrderWriteOff.objects.filter(order=order, status__in=(active_statuses))
            .order_by("-created_at")
            .first()
        )

    @staticmethod
    def add_or_update_item(
        write_off: OrderWriteOff, ware: Ware, quantity: Decimal, date_manufacture
    ) -> OrderWriteOff:
        # Товара нет в заказе.
        order_ware = write_off.order_return.order.find_order_ware(ware)
        if order_ware is None:
            raise EShopException(f"Товар '{ware}' отсутствует в заказе.")

        # Попытка вернуть больше, чем было продано.
        write_off_item = write_off.get_item_by_ware_or_none(ware)
        write_off_item_quantity = (
            write_off_item.quantity if write_off_item else Decimal("0.000")
        )
        write_off_item_quantity += quantity

        if order_ware.order < write_off_item_quantity:
            raise EShopException(
                f"Товар '{ware}' нельзя списать. Продано: {order_ware.order}, списываете: ({write_off_item_quantity})."
            )

        # TODO: если это маркируемый товар, то подобрать марку по ФИФО из заказа.

        write_off.add_or_update_item(ware, quantity, date_manufacture)
        write_off.save()

        return write_off

    @staticmethod
    def update_item(write_off: OrderWriteOff, ware: Ware, date_manufacture):
        write_off.update_item(ware, date_manufacture)
        return write_off

    @staticmethod
    def get_finished_order_return_by_order_or_none(
        order: Order,
    ) -> Union[OrderReturn, None]:
        finished_statuses = (OrderReturnStatus.DONE,)
        return (
            OrderReturn.objects.filter(order=order, status__in=finished_statuses)
            .order_by("-created_at")
            .first()
        )

    @staticmethod
    def add_returned_items(order_return: OrderReturn, order_write_off: OrderWriteOff):
        items = order_return.items if order_return else []
        for item in items:
            order_write_off.add_or_update_item(item.ware, item.quantity, None)

        order_write_off.save()
        return order_write_off

    @staticmethod
    def cancel(order_return: OrderWriteOff) -> OrderWriteOff:
        # todo: Может лучше вообще удалить?
        order_return.status = OrderWriteOffStatus.CANCELED
        order_return.save()
        return order_return

    @staticmethod
    def change_status(
        order_write_off: OrderWriteOff, new_status: OrderWriteOffStatus, comment: str
    ) -> OrderWriteOff:
        order_write_off.status = new_status
        order_write_off.comment = comment
        order_write_off.save()
        return order_write_off
