"""
Утилиты для работы с Kafka записями.

Этот модуль содержит вспомогательные функции для извлечения данных
из Kafka ConsumerRecord и форматирования их для логирования.
"""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


def get_record_key(record: Any) -> Optional[str]:
    """
    Извлекает ключ из Kafka записи с обработкой bytes.

    Args:
        record: Kafka ConsumerRecord или объект с атрибутом key

    Returns:
        Строковое представление ключа или None
    """
    key = getattr(record, "key", None)
    if isinstance(key, bytes):
        key = key.decode("utf-8", errors="replace")
    return key


def get_record_value(record: Any) -> str:
    """
    Извлекает значение из Kafka записи с обработкой bytes.

    Args:
        record: Kafka ConsumerRecord или объект с атрибутом value

    Returns:
        Строковое представление значения
    """
    value = getattr(record, "value", "")
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return value


def record_to_str(record: Any) -> str:
    """
    Форматирует Kafka запись в строку для логирования.

    Args:
        record: Kafka ConsumerRecord или KafkaErrorMessage

    Returns:
        Строка вида "topic=X, partition=Y, offset=Z, key=K"

    Example:
        'topic=orders, partition=0, offset=12345, key=ORDER-001'
    """
    topic = getattr(record, "topic", "")
    partition = getattr(record, "partition", "")
    offset = getattr(record, "offset", "")
    key = get_record_key(record)
    return f"topic={topic}, partition={partition}, offset={offset}, key={key}"
