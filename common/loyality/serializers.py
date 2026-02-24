from rest_framework.fields import DecimalField
from rest_framework_dataclasses.serializers import DataclassSerializer

from common.loyality.dto import LoyalityOrder, OrderProduct


class OrderProductBaseModelSerializer(DataclassSerializer):
    amount = DecimalField(max_digits=10, decimal_places=5)
    quantity = DecimalField(max_digits=10, decimal_places=5)
    bonus_amount = DecimalField(max_digits=10, decimal_places=5, allow_null=True)

    class Meta:
        dataclass = OrderProduct
        fields = "__all__"


class LoyalityOrderSerializer(DataclassSerializer):
    products = OrderProductBaseModelSerializer(many=True)

    class Meta:
        dataclass = LoyalityOrder
        fields = "__all__"
