from rest_framework_mongoengine.serializers import DocumentSerializer
from rest_framework.fields import SerializerMethodField
from .models import HMSUser


class HMSUserSerializer(DocumentSerializer):
    id = SerializerMethodField("_get_id")
    fio = SerializerMethodField("_get_fio")

    class Meta:
        model = HMSUser
        fields = (
            "id",
            "fio",
            "UserName",
            "UserOS",
            "isValid",
            "isMerch",
            "barcode",
            "session_start",
            "proxy",
            "newSession",
        )

    def _get_id(self, obj):
        return obj.UserId

    def _get_fio(self, obj):
        return obj.UserFIO
