from dataclasses import dataclass, field

from django.utils.timezone import now


def default_created_at() -> str:
    return str(now().strftime("%Y-%m-%d %H:%M:%S.%f"))


@dataclass
class BaseOrderCommand:
    key: str
    order_id: str
    created_by: str
    source_type: str
    created_at: str = field(default_factory=default_created_at)
    name: str = field(
        default="",
        metadata={"serializer_kwargs": {"allow_blank": True}},
    )


@dataclass
class PickingOrderStartCommand(BaseOrderCommand):
    """Команда установки отборки"""

    name: str = "PickingOrderStartCommand"


@dataclass
class DeliveringOrderStartCommand(BaseOrderCommand):
    """Команда установки доставки"""

    name: str = "DeliveringOrderStartCommand"
