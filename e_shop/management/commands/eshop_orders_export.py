# import logging
import json
import argparse
import logging

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from e_shop.models import Order, Picking, Box


logger = logging.getLogger(__name__)


class CustomEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, (Order, Picking, Box)):
            return json.loads(o.to_json())
        return super().default(o)


class Command(BaseCommand):
    help = "Выгружает список заказов и связанных объектов в json."

    def handle(self, *args: Any, **options: Any) -> None:
        orders = Order.objects.filter(order_id__in=options["orders_id"])
        pickings = [order.boxes[0]["picking"] for order in orders]
        boxes = [order.boxes[0]["box"] for order in orders]

        out_data = {
            "orders": list(orders),
            "boxes": boxes,
            "pickings": pickings,
        }
        json_data = json.dumps(out_data, indent=4, cls=CustomEncoder)

        out_file = options["file"]
        out_file.write(json_data)
        out_file.close()

        logger.info(f"Выгружено заказов: {len(orders)}")
        self.print_ids(orders)

        logger.info(f"Выгружено отборок: {len(pickings)}")
        self.print_ids(pickings)

        logger.info(f"Выгружено коробок: {len(boxes)}")
        self.print_ids(boxes)

    def print_ids(self, objs):
        for obj in objs:
            logger.info(f"    {obj.pk}")

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "file", type=argparse.FileType("w"), help="Путь к файлу выгрузки."
        )
        parser.add_argument(
            "orders_id",
            type=int,
            nargs="+",
            help="Список номеров заказов для выгрузки (order_id).",
        )
