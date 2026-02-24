import logging

from typing import Any
import datetime
from django.core.management.base import BaseCommand, CommandParser

from common.user_activity.services import (
    create_message_for_kafka,
    send_message_to_kafka,
)

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Отправляет активности пользователей, за указанную дату, в Kafka."

    def handle(self, *args: Any, **options: Any) -> None:
        date = options["date"]

        message = create_message_for_kafka(date)
        send_message_to_kafka(message)

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "date",
            type=lambda s: datetime.datetime.strptime(s, r"%Y-%m-%d"),
            help="Дата за которую нужно отправить активности в Kafka. Формат даты: 2023-02-25.",
        )
