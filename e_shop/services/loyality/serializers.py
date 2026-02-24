from rest_framework_dataclasses.serializers import DataclassSerializer

from e_shop.services.loyality.dto import (
    BaseOrderCommand,
    DeliveringOrderStartCommand,
    PickingOrderStartCommand,
)


class BaseOrderCommandSerializer(DataclassSerializer):
    class Meta:
        dataclass = BaseOrderCommand


class PickingOrderStartCommandSerializer(DataclassSerializer):
    class Meta:
        dataclass = PickingOrderStartCommand


class DeliveringOrderStartCommandSerializer(DataclassSerializer):
    class Meta:
        dataclass = DeliveringOrderStartCommand
