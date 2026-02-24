import json
import logging
import time
from abc import abstractmethod
from typing import Generic, TypeVar, List, Optional, Any

from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError

from constance import config
from common.exceptions import KafkaMessageSendError
from common.helpers import JSONUniversalEncoder
from nevada.settings import (
    KAFKA_API_VERSION,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_CONSUMER_GROUP_ID,
    KAFKA_RETRIES,
    KAFKA_SASL_MECHANISM,
    KAFKA_SASL_PLAIN_PASSWORD,
    KAFKA_SASL_PLAIN_USERNAME,
    KAFKA_SECURITY_PROTOCOL,
)

logger = logging.getLogger(__name__)


def value_serializer(message: str) -> bytes:
    return json.dumps(message, cls=JSONUniversalEncoder).encode("utf-8")


def create_kafka_producer_from_settings() -> KafkaProducer:
    """
    Создает и возвращает экземпляр KafkaProducer на основе настроек из конфигурации.

    Returns:
        KafkaProducer: Экземпляр KafkaProducer с настройками из конфигурации.
    """
    return KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        sasl_plain_username=KAFKA_SASL_PLAIN_USERNAME,
        sasl_plain_password=KAFKA_SASL_PLAIN_PASSWORD,
        sasl_mechanism=KAFKA_SASL_MECHANISM,
        security_protocol=KAFKA_SECURITY_PROTOCOL,
        api_version=KAFKA_API_VERSION,
        acks="all",
        retries=KAFKA_RETRIES,
        value_serializer=value_serializer,
    )


def produce_to_kafka(topic: str, key: str, message: dict) -> None:
    """
    Отправляет данные сообщения в Kafka с автоматической сериализацией в JSON.
    ВАЖНО: не использовать, если нужно отправить множество сообщений, т.к. на каждый вызов создается producer!

    :param topic: Название топика в Kafka.
    :param key: Ключ сообщения.
    :param message: JSON-сообщение для отправки.
    :raises: KafkaError в случае ошибки отправки.
    """
    try:
        message_key = bytes(str(key), encoding="utf-8")
        message_headers = [("content-encoding", b"json")]

        producer = create_kafka_producer_from_settings()
        future = producer.send(topic, message, key=message_key, headers=message_headers)
        producer.flush()
        future.get(timeout=30)

        producer.close(timeout=30)

    except KafkaError as e:
        raise KafkaMessageSendError(
            f"Ошибка отправки данных в Kafka. Topic: {topic}, key={key}. {e}"
        )
    finally:
        producer.close(timeout=30)


def create_kafka_consumer_from_settings(
    topic: str,
    group_id: str = KAFKA_CONSUMER_GROUP_ID,
    auto_offset_reset: str = "earliest",
    enable_auto_commit: bool = True,
) -> KafkaConsumer:
    """
    Создает и возвращает экземпляр KafkaConsumer на основе настроек из конфигурации.

    Args:
        topic (str): Имя топика Kafka, к которому подключаемся.
        group_id (str): Идентификатор группы потребителей.
        auto_offset_reset (str, optional): Начальное смещение при чтении. По умолчанию - "earliest".
        enable_auto_commit (bool, optional): Разрешить автоматическую фиксацию смещения. По умолчанию - True.

    Returns:
        KafkaConsumer: Экземпляр KafkaConsumer с настройками из конфигурации.
    """
    return KafkaConsumer(
        topic,
        group_id=group_id,
        auto_offset_reset=auto_offset_reset,
        enable_auto_commit=enable_auto_commit,
        value_deserializer=lambda val: val.decode("utf-8"),
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        sasl_plain_username=KAFKA_SASL_PLAIN_USERNAME,
        sasl_plain_password=KAFKA_SASL_PLAIN_PASSWORD,
        sasl_mechanism=KAFKA_SASL_MECHANISM,
        security_protocol=KAFKA_SECURITY_PROTOCOL,
        api_version=KAFKA_API_VERSION,
    )


T = TypeVar("T")


class LoaderService(Generic[T]):
    def __init__(self, topic: str) -> None:
        self.topic = topic
        self.consumer = create_kafka_consumer_from_settings(
            topic, enable_auto_commit=False
        )

    def load(self, max_records: int = config.KAFKA_MAX_RECORDS_PER_POLL) -> List[T]:
        """
        Загружает из кафки сообщения и обрабатывает их.
        Обратно, возвращает только записи записанные в последней пачке.
        """

        handled_messages: List[T] = []

        try:
            while True:
                handled_messages = []
                records = self.consumer.poll(timeout_ms=15000, max_records=max_records)
                total_in_batch: int = sum(len(v) for v in records.values())
                logger.info(
                    f"LoaderService: Пачка Получена. ('topic': {self.topic}, 'records' {total_in_batch})",
                )
                if len(records) == 0:
                    logger.info(
                        f"LoaderService: Нет записей для обработки. ('topic': {self.topic}),"
                    )
                    self.consumer.commit()
                    break
                for topic_partition, record_list in records.items():
                    for record in record_list:
                        handled_message = self._handle_record(record)

                        if handled_message:
                            handled_messages.append(handled_message)
                self.consumer.commit()
                logger.info(
                    f"LoaderService: Пачка обработана ('topic': {self.topic}, 'records' {total_in_batch})",
                )

        except Exception as e:
            logger.exception(e)
        except KeyboardInterrupt:
            pass
        finally:
            self._close()

        return handled_messages

    def _close(self) -> None:
        # Хак для исправления ошибки: https://github.com/dpkp/kafka-python/issues/1583
        time.sleep(3)
        self.consumer.close()

    @abstractmethod
    def _handle_record(self, record: Any) -> Optional[T]:
        pass
