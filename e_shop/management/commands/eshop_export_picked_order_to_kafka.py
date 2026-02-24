import logging

from typing import List

from django.core.management.base import BaseCommand, CommandParser

from e_shop.services import loyality_picked_order_exporter_service

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Отправляет отобранный заказа в Kafka в формате данных сервиса лояльности."

    def handle(self, *args: List, **options: str) -> None:
        pk = options["pk"]
        loyality_picked_order_exporter_service.export_picked_order_to_kafka(pk)

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "pk",
            type=str,
            help="Идентификатор заказа, результаты отборки торого нужно выгрузить в Kafka",
        )
