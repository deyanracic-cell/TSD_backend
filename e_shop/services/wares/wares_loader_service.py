import json
import logging
from typing import Any, List, Optional

from common.kafka import LoaderService
from common.kafka_mixins import ErrorHandlingMixin
from common.kafka_utils import get_record_value
from e_shop.models import MarkedProductionType, Segment, Ware, WareBarcode, WareUnit
from e_shop.services.wares.dto import WareFrom1C
from e_shop.services.wares.serializers import (
    WareFrom1CSerializer,
    normalize_vat,
)

logger = logging.getLogger("wares_loader")
# Сокрытие избыточных сообщений по взаимодействию с kafka.
logging.getLogger("kafka").setLevel(logging.INFO)


class WaresLoaderService(ErrorHandlingMixin, LoaderService[Ware]):
    """Сервис загрузки товаров из Kafka."""

    def _handle_record(self, record: Any) -> Optional[Ware]:
        """Обработка сообщения из кафки через миксин с error handling."""
        return self._handle_record_safe(record)

    def _process_record_value(self, record: Any) -> Optional[Ware]:
        """
        Общая логика обработки record.value для Kafka сообщений.
        """
        record_value = get_record_value(record)
        ware_data = json.loads(record_value)
        if not ware_data:
            return None

        ware_data["vat"] = normalize_vat(ware_data.get("vat"))

        deserializer = WareFrom1CSerializer(data=ware_data)
        deserializer.is_valid(raise_exception=True)
        ware_from_1c: WareFrom1C = deserializer.validated_data

        logger.info(f"Получены данные товара из 1С: {ware_from_1c}")

        return self._create_or_update_ware(ware_from_1c)

    def _create_or_update_ware(self, ware_from_1c: WareFrom1C) -> Ware:
        ware: Ware = Ware.objects(code=ware_from_1c.code).first()
        if ware is None:
            ware = Ware.objects.create_or_update(
                code=ware_from_1c.code,
                name=ware_from_1c.name,
                segment=ware_from_1c.segment,
            )
            ware.save()

        # Сохранение штрихкодов
        barcodes: List[WareBarcode] = []
        for ware_1c_barcode in ware_from_1c.barcodes:
            barcodes.append(
                WareBarcode(
                    barcode=ware_1c_barcode.barcode,
                    unit=ware_1c_barcode.unit,
                    is_main_unit=ware_1c_barcode.mainUnit,
                )
            )

        ware.update(
            set__code=ware_from_1c.code,
            set__name=ware_from_1c.name,
            set__segment=ware_from_1c.segment,
            set__segment_obj=self._get_or_create_segment(ware_from_1c),
            set__guid=ware_from_1c.guid,
            set__wares_class=ware_from_1c.waresClass,
            set__weight=ware_from_1c.weightbarcode,
            set__alcohol=ware_from_1c.alcohol,
            set__compound_alcohol=ware_from_1c.compoundAlcohol,
            set__is_mercury=ware_from_1c.isMercury,
            set__is_deleted=ware_from_1c.isDeleted,
            set__sales_restriction_18=ware_from_1c.salesRestriction18,
            set__mpp=ware_from_1c.mpp,
            set__plu=ware_from_1c.plu,
            set__unit=self._create_ware_unit(ware_from_1c),
            set__images=ware_from_1c.images,
            set__picture=self._get_first_image(ware_from_1c),
            set__marking_type=self._create_marking_type(ware_from_1c),
            set__vat=ware_from_1c.vat,
            set__barcodes=barcodes,
            set__measure=ware_from_1c.unit.main,
        )

        ware.reload()
        return ware

    def _get_first_image(self, ware_from_1c: WareFrom1C) -> str:
        if not ware_from_1c.images:
            return ""
        return ware_from_1c.images[0]

    def _create_ware_unit(self, ware_from_1c: WareFrom1C) -> WareUnit:
        if not ware_from_1c.unit:
            return WareUnit(ratio="", name="", main="")

        return WareUnit(
            ratio=ware_from_1c.unit.ratio,
            name=ware_from_1c.unit.name,
            main=ware_from_1c.unit.main,
        )

    def _create_marking_type(self, ware_from_1c: WareFrom1C) -> MarkedProductionType:
        type_code = (
            ware_from_1c.markedProductionType.code
            if ware_from_1c.markedProductionType.code is not None
            else ""
        )
        return MarkedProductionType(
            code=type_code,
            name=ware_from_1c.markedProductionType.name,
        )

    def _get_or_create_segment(self, ware_from_1c: WareFrom1C) -> Optional[Segment]:
        if not ware_from_1c.segmentID:
            return None

        segment = Segment.objects.get_or_create(
            segment_id=ware_from_1c.segmentID, name=ware_from_1c.segment
        )

        return segment


def _update_ware_picture(ware: Ware, images: List[str]) -> None:
    if not images:
        return
    ware.modify(picture=images[0])
