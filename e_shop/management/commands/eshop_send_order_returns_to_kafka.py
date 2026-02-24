import logging

from typing import Any
import datetime
from django.core.management.base import BaseCommand, CommandParser

from e_shop.order_returns.services.order_return_service import OrderReturnService

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Отправляет возвраты, за указанную дату, в Kafka."

    def handle(self, *args: Any, **options: Any) -> None:
        date = options["date"]

        message = OrderReturnService.create_order_returns_message_for_kafka(date)
        OrderReturnService.send_order_returns_message_to_kafka(message)

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "date",
            type=lambda s: datetime.datetime.strptime(s, r"%Y-%m-%d"),
            help="Дата за которую нужно отправить возвраты в Kafka. Формат даты: 2023-02-25.",
        )
