import logging
from uuid import uuid4

from kafka import KafkaProducer

from common.exceptions import KafkaMessageSendError
from e_shop.models import OrderCheque, OrderSoftChequeReturn

logger = logging.getLogger(__name__)
logger.setLevel(logging.WARNING)


class KafkaPublisherService:
    def __init__(self, producer: KafkaProducer):
        self.producer = producer

    def send(self, topic: str, key: str, message: dict) -> None:
        self._send(topic, key, message)

    def _send(self, topic: str, key: str, message: dict) -> None:
        message_key = bytes(key, encoding="utf-8")
        message_headers = [
            ("content-encoding", b"json"),
            ("x-exchange-id", bytes(str(uuid4()), encoding="utf-8")),
        ]

        try:
            future = self.producer.send(
                topic, message, key=message_key, headers=message_headers
            )
            self.producer.flush()
            future.get(timeout=30)

            logger.info(
                f"Выполнена успешная отправка сообщения: Topic={topic}, key={key}."
            )
            logger.debug(f"Сообщение: {message}")

        except KafkaMessageSendError as e:
            logger.error(f"Ошибка отправки сообщения в Kafka. {e}")
            raise KafkaMessageSendError(f"Ошибка отправки данных в Kafka. {e}")

    def close(self) -> None:
        self.producer.close(timeout=30)


class KafkaPublisherServiceCheque(KafkaPublisherService):
    def __init__(self, producer: KafkaProducer):
        super().__init__(producer)

    def send_cheque(self, topic: str, cheque: OrderCheque) -> None:
        cheque_message = {
            "cheque_id": cheque.cheque_id,
            "date": cheque.date.isoformat(),
            "type": cheque.type,
            "order_number": cheque.order_number,
            "data": cheque.data,
        }
        self._send(topic, cheque.order_number, cheque_message)


class KafkaPublisherServiceChequeReturn(KafkaPublisherService):
    def __init__(self, producer: KafkaProducer):
        super().__init__(producer)

    def send_cheque(self, topic: str, cheque: OrderSoftChequeReturn) -> None:
        cheque_message = {
            "cheque_id": cheque.cheque_id,
            "date": cheque.date.isoformat(),
            "order_id": cheque.order_id,
            "items": [
                {
                    "code": item.code,
                    "name": item.name,
                    "barcode": item.barcode,
                    "measure": item.measure,
                    "vat": item.vat,
                    "quantity": item.quantity,
                    "price": item.price,
                    "marks": [
                        {
                            "mark": mark.mark,
                            "quantity": mark.quantity,
                        }
                        for mark in item.marks
                    ],
                }
                for item in cheque.items
            ],
            "payment": {
                "sum": cheque.payment.sum,
                "payment_type": cheque.payment.payment_type,
            },
        }
        self._send(topic, cheque.cheque_id, cheque_message)
