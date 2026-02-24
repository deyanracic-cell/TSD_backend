import logging
from datetime import datetime
from typing import Dict, List

from kafka.errors import KafkaError

from constance import config
from common.kafka import create_kafka_producer_from_settings
from common.user_activity.models import HMSUserActivity
from e_shop.exceptions import EShopException
from nevada.settings import SHOP_GUID

logger = logging.getLogger(__name__)


def _get_activity_by_day(date: datetime) -> List[HMSUserActivity]:
    activity = HMSUserActivity.objects.activity_by_day(date)
    return activity


def send_message_to_kafka(message: dict) -> None:
    if not message["activities"]:
        logger.info(
            f"Нечего отправлять. Данные активности за {message['date']} отсутствуют."
        )

    if not SHOP_GUID:
        logger.warning(
            "Не заполнен GUID магазина. Выгрузка активности не будет выполнена."
        )
        return

    message_key = bytes(message["date"], encoding="utf-8")
    message_headers = [
        ("content-encoding", b"json"),
        ("shop_guid", bytes(SHOP_GUID, encoding="utf-8")),
    ]

    try:
        # Сокрытие избыточных сообщений по взаимодействию с kafka.
        logging.getLogger("kafka").setLevel(logging.INFO)

        producer = create_kafka_producer_from_settings()
        future = producer.send(
            config.REPORT_USERS_ACTIVITY_TOPIC,
            message,
            key=message_key,
            headers=message_headers,
        )
        producer.flush()
        future.get(timeout=30)

        logger.info(
            f"Выполнена успешная отправка активности за {message['date']} в Kafka."
        )

    except KafkaError as e:
        logger.error(f"Ошибка отправки активности в Kafka за {message['date']}. {e}")
        raise EShopException(message=f"Ошибка отправки данных в Kafka. {e}")
    finally:
        producer.close(timeout=30)


def create_message_for_kafka(date: datetime) -> dict:
    activities = _get_activity_by_day(date)
    result: Dict[int, List[Dict[str, str]]] = {}
    for activity in activities:
        result.setdefault(activity.user_id, []).append(
            {
                "activity_type": activity.type.name,
                "start_date": activity.start.isoformat(),
                "end_date": activity.end.isoformat(),
            }
        )

    return {
        "date": date.isoformat(),
        "activities": [
            {"user": key, "activiti": value} for key, value in result.items()
        ],
    }
