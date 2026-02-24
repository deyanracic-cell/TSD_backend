from django.apps import AppConfig


class EShopConfig(AppConfig):
    name = "e_shop"

    def ready(self) -> None:
        import e_shop.signals  # noqa: F401

        return super().ready()
