import dataclasses
import logging
import time

from typing import Dict, Optional

from kafka.errors import KafkaError

from common.kafka import create_kafka_producer_from_settings
from common.loyality import dto
from e_shop.exceptions import EShopException
from e_shop.models import Order
from nevada.settings import (
    KAFKA_PICKED_ORDER_TOPIC,
    KAFKA_MARKETPLACE_PICKED_ORDER_TOPIC,
)

logger = logging.getLogger(__name__)


def export_picked_order_to_kafka(order_pk: str) -> None:
    order = Order.objects.filter(pk=str(order_pk)).first()
    if not order:
        logger.warning(f"Заказ pk={order_pk} не найден, выгрузка в Kafka прервана.")
        return
    if not order._complete:
        logger.warning(
            f"Отборка заказа {order_pk} еще не выполнена, выгрузка заказа в Kafka прервана."
        )
        return

    # Сокрытие избыточных сообщений по взаимодействию с kafka.
    logging.getLogger("kafka").setLevel(logging.INFO)

    try:
        producer = create_kafka_producer_from_settings()
    except KafkaError as e:
        logger.exception(
            f"Ошибка создания Kafka producer для заказа {order_pk} (order_number={order.number})."
        )
        raise EShopException(message=f"Ошибка создания Kafka producer. {e}")

    try:
        message = _create_picked_order_message(order)
        message_key = bytes(str(order.order_id), encoding="utf-8")
        message_headers = [("content-encoding", b"json")]

        future = producer.send(
            KAFKA_PICKED_ORDER_TOPIC, message, key=message_key, headers=message_headers
        )
        producer.flush()
        future.get(timeout=30)

        logger.info(f"Отборка заказа {order_pk} выгружена в Kafka.")

    except KafkaError as e:
        logger.exception(
            "Ошибка отправки результата отборки по заказу "
            f"{order_pk} (order_number={order.number}) в Kafka. "
            f"(topic={KAFKA_PICKED_ORDER_TOPIC})"
        )
        raise EShopException(message=f"Ошибка отправки данных в Kafka. {e}")
    finally:
        time.sleep(3)
        producer.close(timeout=30)


def export_picked_marketplace_order_to_kafka(order_pk: str) -> None:
    """Отправляет результаты отборки по заказу с маркетплейса в Kafka."""
    order = Order.objects.get(pk=str(order_pk))
    if not order._complete:
        raise EShopException("Заказ не завершен.")

    try:
        message = _create_picked_order_message(order)
        message_key = bytes(str(order.order_id), encoding="utf-8")
        message_headers = [("content-encoding", b"json")]
        producer = create_kafka_producer_from_settings()
        future = producer.send(
            KAFKA_MARKETPLACE_PICKED_ORDER_TOPIC,
            message,
            key=message_key,
            headers=message_headers,
        )
    except KafkaError as e:
        logger.error(
            f"Ошибка отправки результата отборки по заказу {order_pk} в Kafka. {e}"
        )
        raise EShopException(message=f"Ошибка отправки данных в Kafka. {e}")
    finally:
        producer.flush()
        future.get(timeout=30)


def _create_picked_order_message(order: Order) -> Dict:
    picked_order = _order_to_picked_order(order)

    return dataclasses.asdict(picked_order)


def _create_picker_dto(order: Order) -> Optional[dto.ExchangeMessagePicker]:
    """Создает DTO пикера для заказа."""
    picker = order.find_picker_user()
    if picker:
        return dto.ExchangeMessagePicker(
            picker_id=str(picker.UserId), fio=picker.UserFIO
        )
    return None


def _order_to_picked_order(order: Order) -> dto.ExchangeMessagePickedOrder:
    picker_dto = _create_picker_dto(order)
    picked_order = dto.ExchangeMessagePickedOrder(
        order_id=str(order.order_id), products=[], picker=picker_dto
    )
    for order_ware in order.order_wares:
        for picked_ware in order_ware.ware_pickings:
            marks = [mark.to_mongo().to_dict() for mark in picked_ware.marks]
            picked_order.products.append(
                dto.PickedProduct(
                    picked_ware.ware.code,
                    picked_ware.quantity,
                    order_ware.ware.code,
                    marks,
                )
            )

    return picked_order
