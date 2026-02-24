from rest_framework_mongoengine.serializers import (
    DocumentSerializer,
    EmbeddedDocumentSerializer,
)
from .models import (
    Ware,
    Unit,
    Interface,
    InterfaceWare,
    User,
    SoftChequeWare,
    SoftCheque,
)


class UserSerializer(DocumentSerializer):
    class Meta:
        model = User
        fields = ("user_id", "barcode", "user_name", "user_fio")


class UnitSerializer(DocumentSerializer):
    class Meta:
        model = Unit
        fields = (
            "id",
            "name",
            "ratio",
            "main",
            "unit_name",
        )


class WareSerializer(DocumentSerializer):
    class Meta:
        model = Ware
        fields = (
            "id",
            "code",
            "barcode",
            "name",
            "price",
        )


class InterfaceWareSerializer(EmbeddedDocumentSerializer):
    ware = WareSerializer()
    unit = UnitSerializer()

    class Meta:
        model = InterfaceWare
        fields = ("status", "ware", "unit")


class InterfaceSerializer(DocumentSerializer):
    wares = InterfaceWareSerializer(many=True)
    users = UserSerializer(many=True)

    class Meta:
        model = Interface
        fields = ("id", "name", "wares", "users")


class SoftChequeWareSerializer(EmbeddedDocumentSerializer):
    ware = WareSerializer()

    class Meta:
        model = SoftChequeWare
        fields = (
            "ware",
            "quantity",
        )


class SoftChequeSerializer(DocumentSerializer):
    interface = InterfaceSerializer()
    wares = SoftChequeWareSerializer(many=True)

    class Meta:
        model = SoftCheque
        fields = (
            "id",
            "interface",
            "date",
            "wares",
        )
