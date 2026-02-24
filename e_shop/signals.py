import logging

logger = logging.getLogger(__name__)


# def handle_order_creation(cls: Any, sender: Any, document: Order, **kwargs: Dict[str, Any]) -> None:
#     logger.warning(f"Signal: Order.post_save. Order: {document}")
#     if "created" in kwargs:
#         logger.warning(f"Signal: Order.post_save created. Order: {document}")


# # Для моделей mongonegine невомзожно использовать декораторы, поэтому биндим обработчик через connect.
# signals.post_save.connect(handle_order_creation, sender=Order)
