from django.core.management.base import BaseCommand
from constance import config


class Command(BaseCommand):
    def handle(self, *args, **options):
        # Использовать в том случае если нужно сбросить константу типа базы данных до "Orion DB"
        if config.SKUD_VERSION == "orion" and not config.SKUD_DATABASE:
            config.SKUD_DATABASE = "Orion_1_20_3_8_"
