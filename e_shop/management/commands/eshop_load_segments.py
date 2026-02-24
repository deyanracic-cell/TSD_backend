import json
import logging
from typing import Any, Optional

from django.core.management.base import BaseCommand

from common.helpers import kafka_record_to_str
from common.kafka import LoaderService
from e_shop.models import Segment

logger = logging.getLogger(__name__)
# Сокрытие избыточных сообщений по взаимодействию с kafka.
logging.getLogger("kafka").setLevel(logging.INFO)


class Command(BaseCommand):
    def handle(self, *args, **options):
        loader = SegmentsLoaderService("test-nevada.rn.lks.nomenclature-segments")
        loader.load()
        logger.info("Segments loaded")


class SegmentsLoaderService(LoaderService[Segment]):
    def _handle_record(self, record: Any) -> Optional[Segment]:
        try:
            logger.debug(f"Обработка сообщения: {kafka_record_to_str(record)}")

            segment_data = json.loads(record.value)
            if not segment_data:
                return None

            logger.info(f"Получены данные сегмента из 1С: {segment_data}")

            return self._create_or_update_segment(segment_data)

        except Exception as e:
            logger.error(
                f"Ошибка загрузки сегмента: {kafka_record_to_str(record)}. {e}"
            )
            raise

    def _create_or_update_segment(self, segment_data: dict) -> Optional[Segment]:
        segment = Segment.objects.get_or_create(
            segment_id=segment_data["Id"], name=segment_data["Наименование"]
        )
        return segment
