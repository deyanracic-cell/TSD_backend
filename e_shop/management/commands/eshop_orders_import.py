import logging
import json
import argparse

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from e_shop.models import Order, Picking, Box


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Загружает список заказов и связанные объекты из json."

    def handle(self, *args: Any, **options: Any) -> None:
        data = json.load(options["file"])

        orders = [
            Order.from_json(json.dumps(order), created=True) for order in data["orders"]
        ]
        pickings = [
            Picking.from_json(json.dumps(picking), created=True)
            for picking in data["pickings"]
        ]
        boxes = [Box.from_json(json.dumps(box), created=True) for box in data["boxes"]]

        self.save_objects(orders, Order)
        self.save_objects(pickings, Picking)
        self.save_objects(boxes, Box)

    def save_objects(self, objects, ObjecModel):
        logger.info(f"Загрузка данных в модель {ObjecModel}:")
        for obj in objects:
            exist_obj = ObjecModel.objects(pk=obj.pk).first()
            if exist_obj:
                exist_obj.delete()
                logger.info(f"    Удален старый обект: {obj.pk}")

            obj.save()
            logger.info(f"    Создан новый объект: {obj.pk}")
        logger.info(f"Итого загружено: {len(objects)}\n")

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "file", type=argparse.FileType("r"), help="Путь к файлу загрузки."
        )
