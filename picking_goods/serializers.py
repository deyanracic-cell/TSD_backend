from rest_framework_mongoengine.serializers import DocumentSerializer
from .models import Pallet, Ware, OrderWare


class WareSerializer(DocumentSerializer):
    # order = SerializerMethodField("_get_order")

    class Meta:
        model = Ware
        fields = ("code", "name", "create_date", "total_count", "rest")

    def _get_order(self, obj):
        order_ware = OrderWare.objects.filter(
            task_code=obj.task_code, code=obj.code
        ).first()

        if order_ware:
            return order_ware.order
        return obj.total_count


class PalletSerializer(DocumentSerializer):
    """Пользователи мониторинга"""

    wares = WareSerializer(many=True, read_only=True)

    class Meta:
        model = Pallet
        depth = 2
        fields = (
            "pallet_barcode",
            "pallet_code",
            "site_name",
            "position",
            "site_barcode",
            "wares",
        )
