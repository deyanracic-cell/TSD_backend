import logging

from e_shop.models import Order
from e_shop.services.cashbox.service import CashboxService
from nevada.celery import app

logger = logging.getLogger(__name__)


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def create_loyality_order_cheque(order_pk: str) -> None:
    order: Order = Order.objects.get(pk=order_pk)

    if order.cashbox_doc:
        cheque = CashboxService().update_order_cheque(order)
    else:
        cheque = order.cheque_barcode or CashboxService().create_order_cheque(order)

    logger.info(f"Для заказа #{order.number} создан кассовый документ: {cheque}")
