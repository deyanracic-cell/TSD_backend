import logging

from typing import Any
from django.core.management.base import BaseCommand, CommandParser

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Загружает новые чеки из сервиса Комтет."

    def handle(self, *args: Any, **options: Any) -> None:
        # date = options['date']
        from e_shop.tasks import load_komtet_cheques

        load_komtet_cheques()

    def add_arguments(self, parser: CommandParser) -> None:
        pass
