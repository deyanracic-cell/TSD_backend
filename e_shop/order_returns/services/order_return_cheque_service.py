from datetime import datetime
from typing import List, Any
from uuid import uuid4

from komtet_kassa_sdk.v2 import (
    PaymentType,
)

from common.cashbox.base import CashboxPosition
from e_shop.models import (
    OrderSoftChequeReturn,
    Order,
    OrderSoftChequeReturnItem,
    OrderSoftChequeReturnItemsMark,
    OrderSoftChequeReturnPayment,
)
from e_shop.order_returns.models import OrderReturn
from e_shop.services.cashbox.service import CashboxService
from e_shop.tasks import send_soft_return_cheque_to_kafka


def create_return_cheque(order_return: OrderReturn) -> str:
    cashbox_service: CashboxService = CashboxService()
    cashbox_type = cashbox_service.get_order_cashbox_type(order_return.order)
    cashbox = cashbox_service.get_cashbox_service(order_return.order)

    if cashbox_type == "komtet":
        original_order = order_return.order
        task_id = cashbox.create_sell_return_cheque(
            str(order_return.pk),
            cashbox_service.get_cashbox_positions_from_order_return(order_return),
            [],
            cashbox_service.get_cashbox_client_from_order(original_order),
            cashbox_service.get_cashbox_company_from_settings(),
        )
        return task_id
    else:
        return ""


def create_soft_return_cheque(order_return: OrderReturn) -> None:
    cashbox_type = CashboxService().get_order_cashbox_type(order_return.order)

    if cashbox_type == "komtet":
        original_order = order_return.order
        create_soft_sell_return_cheque(
            order_return,
            original_order,
            cashbox_type,
            CashboxService().get_cashbox_positions_from_order_return(order_return),
        )
    else:
        return


def create_soft_sell_return_cheque(
    order_return: OrderReturn,
    original_order: Order,
    cashbox_type: str,
    positions: List[CashboxPosition],
) -> Any:
    cheque = OrderSoftChequeReturn.objects.get_by_order_return_id_and_type_or_create(
        str(order_return.pk), cashbox_type
    )
    cheque.cheque_id = str(uuid4())
    cheque.cashbox_type = cashbox_type
    cheque.date = datetime.now()
    cheque.order_return = order_return
    cheque.order_return_id = str(order_return.pk)
    cheque.order_id = original_order.order_id
    cheque.items = []

    for pos in positions:
        if pos.marks:
            for mark in pos.marks:
                item = OrderSoftChequeReturnItem(
                    code=pos.code,
                    name=pos.name,
                    barcode=pos.barcode,
                    measure=pos.measure,
                    vat=pos.vat,
                    price=pos.price,
                    quantity=mark.quantity,
                    sugar_containing=pos.sugar_containing,
                    marks=[],
                )

                item.marks.append(
                    OrderSoftChequeReturnItemsMark(
                        mark=mark.mark, quantity=mark.quantity
                    )
                )

                cheque.items.append(item)
        else:
            item = OrderSoftChequeReturnItem(
                code=pos.code,
                name=pos.name,
                barcode=pos.barcode,
                measure=pos.measure,
                vat=pos.vat,
                price=pos.price,
                quantity=pos.quantity,
                sugar_containing=pos.sugar_containing,
                marks=[],
            )

            cheque.items.append(item)

    total_sum = sum((pos.total for pos in positions))
    cheque.payment = OrderSoftChequeReturnPayment(
        sum=total_sum, payment_type=str(PaymentType.CARD)
    )

    cheque.save()
    send_soft_return_cheque_to_kafka.delay(str(cheque.pk))
