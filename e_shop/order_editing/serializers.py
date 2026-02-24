from rest_framework.fields import CharField, IntegerField, SerializerMethodField
from rest_framework.serializers import Serializer
from rest_framework_dataclasses.serializers import DataclassSerializer
from rest_framework_mongoengine.serializers import DocumentSerializer

from e_shop.models import Order
from e_shop.order_editing.dto import EditingWare
from e_shop.order_editing.models import OrderEditing


class OrdersForEditingSerializer(DocumentSerializer):
    class Meta:
        model = Order
        fields = ("order_id", "number", "editing")


class OrderEditingSerializer(DocumentSerializer):
    class Meta:
        model = OrderEditing
        fields = ("id", "order_id")


class OrderEditingRequestSerializer(Serializer):
    order_id = CharField()
    user_id = IntegerField()


class OrderSerializer(DocumentSerializer):
    wares = SerializerMethodField("_get_wares")

    class Meta:
        model = Order
        fields = ("number", "time_slot", "wares")

    def _get_wares(self, obj):
        return [
            {
                "code": picking_ware.ware.code,
                "name": picking_ware.ware.name,
                "barcode": order_ware.barcode,
                "price": picking_ware.price,
                "quantity": picking_ware.quantity,
                "weight": picking_ware.ware.weight,
                "marks": [mark.to_mongo().to_dict() for mark in picking_ware.marks],
                "unit": picking_ware.ware.unit.to_mongo().to_dict()
                if picking_ware.ware.unit
                else None,
            }
            for order_ware in obj.order_wares
            for picking_ware in order_ware.ware_pickings
        ]


class EditingWareSerializer(DataclassSerializer):
    class Meta:
        dataclass = EditingWare
