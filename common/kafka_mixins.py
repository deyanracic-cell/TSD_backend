"""
Миксины для Kafka loader сервисов.

Этот модуль содержит переиспользуемые миксины для обработки ошибок
и повторной обработки сообщений из Kafka.
"""

import logging
import traceback
from typing import Any, Optional

from django.utils import timezone

from e_shop.models import KafkaErrorMessage
from common.kafka_utils import get_record_key, get_record_value, record_to_str

logger = logging.getLogger(__name__)


class ErrorHandlingMixin:
    """
    Миксин для безопасной обработки Kafka сообщений с автоматической
    обработкой ошибок и сохранением битых сообщений для повторной обработки.
    """

    def _handle_record_safe(self, record: Any) -> Optional[Any]:
        """
        Kafka записи с обработкой ошибок.


         Returns:
             Результат обработки или None в случае ошибки
        """
        logger.debug("Обработка сообщения: %s", record_to_str(record))

        # Дедупликация: пропускаем если уже есть необработанное сообщение с таким ключом
        record_key = get_record_key(record)
        if self._has_unprocessed_message(record_key):
            logger.info(
                "Пропуск обработки: уже есть необработанное сообщение с key=%s. "
                "Сохраняем текущее сообщение в хранилище.",
                record_key,
            )
            self._save_kafka_error_message(
                record, "Skipped due to existing unprocessed message with same key."
            )
            return None

        # Обработка с перехватом всех ошибок
        try:
            return self._process_record_value(record)
        except Exception as e:
            logger.error("Ошибка загрузки: %s. %s", record_to_str(record), e)
            self._save_kafka_error_message(record, str(e))
            self._on_processing_error(e, record)
            return None

    def retry_handle_record_value(self, mes: KafkaErrorMessage) -> None:
        """
        Повторная обработка ошибочного сообщения Kafka.

        Args:
            mes: KafkaErrorMessage с данными ошибочного сообщения
        """
        logger.debug("Повторная обработка сообщения: %s", record_to_str(mes))
        try:
            self._process_record_value(mes)
            mes.update(set__processed=True, set__processed_at=timezone.now())
            logger.info(
                "Сообщение Kafka успешно обработано повторно (%s).", record_to_str(mes)
            )
        except Exception as e:
            mes.update(set__processed_at=timezone.now())
            logger.error(
                "Ошибка повторной обработки записи: %s. %s\n%s",
                record_to_str(mes),
                e,
                traceback.format_exc(),
            )

    def _has_unprocessed_message(self, key: Optional[str]) -> bool:
        """
        Проверяет наличие необработанных сообщений с указанным ключом.

        Args:
            key: Ключ сообщения Kafka

        Returns:
            True если есть необработанные сообщения с таким ключом
        """
        if not key:
            return False
        return KafkaErrorMessage.objects(key=key, processed=False).count() > 0

    def _save_kafka_error_message(self, record: Any, error: str) -> None:
        """
        Сохраняет ошибочное сообщение из Kafka в базу для последующей повторной обработки.

        Args:
            record: Kafka ConsumerRecord или KafkaErrorMessage
            error: Текст ошибки
        """
        try:
            from e_shop.models import KafkaErrorMessage

            KafkaErrorMessage.objects.create(
                topic=getattr(record, "topic", ""),
                partition=getattr(record, "partition", 0),
                offset=getattr(record, "offset", 0),
                key=get_record_key(record),
                value=get_record_value(record),
                error=error,
            )
        except Exception as ex:
            logger.error("Ошибка сохранения сообщения Kafka с ошибкой: %s", ex)

    def _on_processing_error(self, error: Exception, record: Any) -> None:
        """
        Hook-метод для специфичной обработки ошибок.

        Переопределите этот метод в наследнике для добавления
        кастомной логики (например, отправка email уведомлений).

        Args:
            error: Исключение, возникшее при обработке
            record: Kafka ConsumerRecord

        Example:
            def _on_processing_error(self, error: Exception, record: Any) -> None:
                if isinstance(error, CriticalError):
                    send_alert_email(str(error))
        """
        pass

    def _process_record_value(self, record: Any) -> Optional[Any]:
        """
        Должен быть реализован в наследнике.

        Args:
            record: Kafka ConsumerRecord или KafkaErrorMessage

        Returns:
            Результат обработки (созданный/обновленный объект модели)
        """
        raise NotImplementedError(
            "Метод _process_record_value должен быть реализован в наследнике"
        )
