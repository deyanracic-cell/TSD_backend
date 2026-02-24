from decimal import Decimal
from typing import Dict, List

from django.core.validators import MinValueValidator
from rest_framework.fields import SerializerMethodField
from rest_framework.serializers import (
    BooleanField,
    CharField,
    DateTimeField,
    DecimalField,
    DictField,
    IntegerField,
    ListField,
    Serializer,
    ValidationError,
)
from rest_framework_mongoengine.serializers import (
    DocumentSerializer,
    EmbeddedDocumentSerializer,
)

from e_shop.models import (
    AnalogWare,
    Box,
    Order,
    OrderBox,
    OrderCashboxDocument,
    OrderCheque,
    OrderWare,
    Picking,
    SiteInfo,
    Ware,
    Zone,
    ZoneElement,
    Segment,
)
from hms_auth.models import HMSUser
from hms_auth.serializers import HMSUserSerializer
from nevada.settings import SOFT_CHEQUES_PREFIX


class ResponseSerializer(Serializer):
    error = BooleanField(default=False, help_text="Флаг ошибки.")
    code = IntegerField(default=0, help_text="Код ошибки (0 - если ошибки нет).")
    message = CharField(default="", help_text="Сообщение об ошибке для пользователя.")
    data = DictField(default={}, help_text="Дополнительные данные (необязательное).")  # type: ignore[assignment]


class ResponseErrorSerializer(ResponseSerializer):
    error = BooleanField(default=False, help_text="Флаг ошибки.")
    code = IntegerField(default=1, help_text="Код ошибки (0 - если ошибки нет).")
    message = CharField(default="", help_text="Сообщение об ошибке для пользователя.")
    data = DictField(default={}, help_text="Дополнительные данные (необязательное).")  # type: ignore[assignment]


class SiteInfoSerializer(DocumentSerializer):
    class Meta:
        model = SiteInfo
        fields = (
            "barcode",
            "name",
        )


class ZoneElementSerializer(EmbeddedDocumentSerializer):
    class Meta:
        model = ZoneElement
        fields = "__all__"


class SegmentSerializer(DocumentSerializer):
    class Meta:
        model = Segment
        fields = "__all__"


class ZoneSerializer(DocumentSerializer):
    racks = ZoneElementSerializer(many=True, required=False)
    segments = ZoneElementSerializer(many=True, required=False)
    segments_obj = SegmentSerializer(many=True, required=False)
    id = CharField(required=False, default=None)

    class Meta:
        model = Zone
        fields = "__all__"

    def get_id(self, obj):
        return str(obj.id)


class WareSerializer(DocumentSerializer):
    site_info = SiteInfoSerializer(many=True)

    class Meta:
        model = Ware
        fields = "__all__"
        # fields = ("code", "name", "balance", "picture", "site_info", )


class BoxSerializer(EmbeddedDocumentSerializer):
    class Meta:
        model = Box
        fields = ("barcode",)


class OrderBoxSerializer(EmbeddedDocumentSerializer):
    barcode = SerializerMethodField("_get_barcode")
    user = SerializerMethodField("_get_user")

    class Meta:
        model = OrderBox
        fields = ("barcode", "user")

    def _get_user(self, obj: OrderBox) -> dict:
        user = obj.get_user()
        return HMSUserSerializer(user).data if user else None

    def _get_barcode(self, obj):
        return obj.box.barcode


class OrderBoxCompactSerializer(EmbeddedDocumentSerializer):
    barcode = SerializerMethodField("_get_barcode")
    user = SerializerMethodField("_get_user")

    class Meta:
        model = OrderBox
        fields = ("barcode", "user")

    def _get_user(self, obj: OrderBox) -> dict:
        user = obj.get_user()
        return user["UserName"] if user else None

    def _get_barcode(self, obj: OrderBox) -> str:
        return obj.box.barcode


class AnalogWareSerializer(EmbeddedDocumentSerializer):
    ware = WareSerializer(allow_null=True)
    price = DecimalField(max_digits=10, decimal_places=3)

    class Meta:
        model = AnalogWare
        fields = ("price", "ware")


class OrderWareSerializer(DocumentSerializer):
    name = SerializerMethodField("_get_name")
    code = SerializerMethodField("_get_code")
    balance = SerializerMethodField("_get_balance")
    status_desk = SerializerMethodField("_get_status_desk")
    picture = SerializerMethodField("_get_picture")
    analogs = AnalogWareSerializer(allow_null=True, many=True)
    site_info = SerializerMethodField("_get_site_info")
    segment = SerializerMethodField("_get_segment")
    balance_site = SerializerMethodField("_get_balance_site")
    price = DecimalField(max_digits=10, decimal_places=3)
    quantity = DecimalField(max_digits=10, decimal_places=3)
    order = DecimalField(max_digits=10, decimal_places=3)
    ware_pickings = SerializerMethodField("_get_ware_pickings")

    class Meta:
        model = OrderWare
        fields = (
            "code",
            "name",
            "balance",
            "status",
            "order",
            "status_desk",
            "required",
            "quantity",
            "site_info",
            "measure",
            "price",
            "picture",
            "analogs",
            "segment",
            "balance_site",
            "ware_pickings",
        )

    def _get_segment(self, obj):
        return obj.ware.segment

    def _get_balance_site(self, obj):
        return obj.ware.balance_site

    def _get_name(self, obj):
        return obj.ware.name

    def _get_picture(self, obj):
        return obj.ware.picture

    def _get_code(self, obj):
        return obj.ware.code

    def _get_balance(self, obj):
        return obj.ware.balance

    def _get_status_desk(self, obj):
        return obj.get_status_display()

    def _get_site_info(self, obj):
        return [SiteInfoSerializer(site_info).data for site_info in obj.ware.site_info]

    def _get_ware_pickings(self, instance: OrderWare):
        result = []
        for ware_picking in instance.ware_pickings:
            ware = ware_picking.ware or instance.ware
            result.append(
                {
                    "ware": {
                        "code": ware.code,
                        "name": ware.name,
                    },
                    "quantity": ware_picking.quantity,
                }
            )
        return result


class OrderCashboxDocumentSerializer(EmbeddedDocumentSerializer):
    class Meta:
        model = OrderCashboxDocument
        fields = ("id", "type", "date")


class OrderSerializer(DocumentSerializer):
    weight = DecimalField(
        max_digits=10, decimal_places=3, help_text="Суммарный вес заказа"
    )
    complete = SerializerMethodField("_get_complete")
    prepared = SerializerMethodField("_get_prepared")
    cheque = SerializerMethodField("_get_cheque")
    boxes = OrderBoxSerializer(
        many=True, help_text="Коробки в которые отбирается заказ."
    )
    cashbox_doc = OrderCashboxDocumentSerializer(
        help_text="Данные документа в кассовом сервисе (заказ для комтет, предварительный чек для сетретеил)."
    )
    order_wares = OrderWareSerializer(many=True, help_text="Товары заказа")
    comment = CharField(help_text="Комментарий")
    phone = SerializerMethodField("_get_phone")

    class Meta:
        model = Order
        fields = (
            "id",
            "number",
            "order_id",
            "weight",
            "time_slot",
            "replacement_method",
            "complete",
            "pause",
            "boxes",
            "cheque",
            "prepared",
            "cashbox_doc",
            "self_delivery",
            "order_wares",
            "comment",
            "phone",
        )

    def _get_phone(self, obj: Order) -> str:
        phone = str(obj.client.phone).strip()
        if not phone:
            return ""
        # Удаляем все символы, кроме цифр
        digits = "".join(filter(str.isdigit, phone))
        if len(digits) != 11:
            return phone  # Неизвестный формат, возвращаем как есть
        if digits.startswith("7") or digits.startswith("8"):
            return f"+7{digits[1:]}"
        return phone

    def _get_prepared(self, obj: Order) -> bool:
        return obj.prepared

    def _get_complete(self, obj: Order) -> bool:
        return obj.complete

    def _get_count_wares(self, obj: Order) -> int:
        return obj.order_wares.__len__()

    def _get_cheque(self, obj: Order) -> str:
        if not obj.cheque:
            return ""
        return "%s%s" % (SOFT_CHEQUES_PREFIX, obj.cheque)

    def _get_complete_wares(self, obj: Order) -> int:
        return [
            x for x in obj.order_wares if x.status != OrderWare.NOT_SELECTED
        ].__len__()


class OrderCompactSerializer(DocumentSerializer):
    boxes = OrderBoxCompactSerializer(
        many=True, help_text="Коробки в которые отбирается заказ."
    )

    class Meta:
        model = Order
        fields = (
            "id",
            "number",
            "order_id",
            "time_slot",
            "status",
            "status_error_description",
            "assembled",
            "boxes",
            "editing",
            "cashbox_doc",
        )

    def _get_boxes(self, obj: Order) -> List[Dict[str, str]]:
        boxes = [
            {"barcode": order_box.box.barcode, "user": ""} for order_box in obj.boxes
        ]
        return boxes


class OldOrderSerializer(DocumentSerializer):
    complete = SerializerMethodField("_get_complete")
    prepared = SerializerMethodField("_get_prepared")
    count_wares = SerializerMethodField("_get_count_wares")
    cheque = SerializerMethodField("_get_cheque")
    boxes = OrderBoxSerializer(many=True)
    cashbox_doc = OrderCashboxDocumentSerializer()
    self_delivery = SerializerMethodField("_get_self_delivery")

    class Meta:
        model = Order
        fields = (
            "order_id",
            "route_id",
            "weight",
            "time_slot",
            "replacement_method",
            "complete",
            "count_wares",
            "pause",
            "boxes",
            "cheque",
            "prepared",
            "cashbox_doc",
            "self_delivery",
        )

    def _get_prepared(self, obj):
        return obj.prepared

    def _get_complete(self, obj):
        return obj.complete

    def _get_count_wares(self, obj):
        return obj.order_wares.__len__()

    def _get_cheque(self, obj):
        if not obj.cheque:
            return ""
        return "%s%s" % (SOFT_CHEQUES_PREFIX, obj.cheque)

    def _get_complete_wares(self, obj):
        return [
            x for x in obj.order_wares if x.status != OrderWare.NOT_SELECTED
        ].__len__()

    def _get_self_delivery(self, obj):
        return obj.self_delivery


class FullOrderSerializer(DocumentSerializer):
    order_wares = OrderWareSerializer(many=True)
    boxes = OrderBoxSerializer(many=True)

    class Meta:
        model = Order
        fields = ("order_id", "order_wares", "boxes", "route_id", "issued", "status")


class PickingSerializer(DocumentSerializer):
    user = SerializerMethodField(
        "_get_user", help_text="Данные пользователя выполняющего отборку"
    )
    orders = OrderSerializer(
        many=True, help_text="Заказы для которых выполняется отборка"
    )

    class Meta:
        model = Picking
        fields = ("id", "active", "user", "zones", "orders", "status")

    def _get_user(self, instance):
        return HMSUserSerializer(instance.get_user()).data


class PickingResponseSerializer(ResponseSerializer):
    data = PickingSerializer()


class ManagementPickingSerializer(DocumentSerializer):
    boxes = SerializerMethodField("_get_boxes")
    user = SerializerMethodField("_get_user")
    zones = ZoneSerializer(many=True)

    class Meta:
        model = Picking
        fields = ("boxes", "user", "zones", "active", "id")

    def _get_boxes(self, obj):
        return [BoxSerializer(box).data for box in obj.get_boxes()]

    def _get_user(self, obj):
        return HMSUserSerializer(obj.get_user()).data


class ManagementOrderSerializer(DocumentSerializer):
    pickings = SerializerMethodField("_get_pickings")
    complete = SerializerMethodField("_get_complete")
    prepared = SerializerMethodField("_get_prepared")
    boxes = OrderBoxSerializer(many=True)
    wares_info = SerializerMethodField("_wares_info")
    order_wares = OrderWareSerializer(many=True)
    zones = SerializerMethodField("_get_zones")

    class Meta:
        model = Order
        fields = (
            "order_id",
            "order_wares",
            "boxes",
            "route_id",
            "issued",
            "pickings",
            "time_slot",
            "complete",
            "prepared",
            "issued",
            "zones",
            "wares_info",
        )

    def _get_pickings(self, obj):
        return [ManagementPickingSerializer(p).data for p in obj.get_pickings()]

    def _get_complete(self, obj):
        return obj.complete

    def _get_prepared(self, obj):
        return obj.prepared

    def _get_zones(self, obj):
        r = {}
        for z in obj.get_zones():
            try:
                key = str(z["zone"].id)
            except AttributeError:
                key = ""
            r[key] = z
            r[key]["zone"] = ZoneSerializer(z["zone"]).data
        return r

    def _wares_info(self, obj):
        return obj.get_wares_info()


class OrderChequeSerializer(DocumentSerializer):
    class Meta:
        model = OrderCheque
        fields = ("cheque_id", "type", "date", "order_id", "order_number", "data")


class ReplacementSerializer(Serializer):
    """Сериализатор для данных замены товара отборки."""

    user_id = IntegerField(required=True)
    order_id = IntegerField(required=True)
    replace = CharField(required=True)
    replacement = CharField(required=True)
    quantity = DecimalField(
        max_digits=16,
        decimal_places=3,
        required=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    mark = CharField(required=False)

    user = SerializerMethodField()
    task = SerializerMethodField()
    order = SerializerMethodField()

    replace_ware = SerializerMethodField()
    replacement_ware = SerializerMethodField()

    def validate(self, attrs):
        replace = attrs.get("replace")
        replacement = attrs.get("replacement")
        if replace == replacement:
            raise ValidationError("Нельзя товар заменять на самого себя.")

        order = self.get_order(attrs)
        user = self.get_user(attrs)
        task = self.get_task(attrs)

        replace_ware = self.get_replace_ware(attrs)
        replacement_ware = self.get_replacement_ware(attrs)

        if replace_ware is None:
            raise ValidationError(f"Не удалось найти товар с кодом {replace}")

        if not order.is_ware_present(replace_ware):
            raise ValidationError(
                f"Заменяемый товар ({replace_ware.code}) отсутствует в заказе."
            )

        if replacement_ware is None:
            raise ValidationError(f"Не удалось найти товар с кодом {replacement}")

        attrs.update(
            {
                "user": user,
                "order": order,
                "task": task,
                "replace_ware": replace_ware,
                "replacement_ware": replacement_ware,
            }
        )

        return super().validate(attrs)

    def validate_user_id(self, value):
        try:
            HMSUser.objects.get(UserId=int(value))
        except HMSUser.DoesNotExist:
            raise ValidationError(f"Пользователь с id={value} отсутствует в системе.")
        return value

    def validate_order_id(self, value):
        try:
            Order.objects.get(order_id=value)
        except Order.DoesNotExist:
            raise ValidationError(f"Заказ №{value} отсутствует в системе.")
        return value

    def get_user(self, instance) -> HMSUser:
        return HMSUser.objects.get(UserId=int(instance.get("user_id")))

    def get_task(self, instance):
        return Picking.objects.get_task(instance.get("user_id"))

    def get_order(self, instance) -> Order:
        return Order.objects.get(order_id=instance.get("order_id"))

    def get_replace_ware(self, instance) -> Ware:
        return Ware.objects.get_by_code(instance.get("replace"))

    def get_replacement_ware(self, instance) -> Ware:
        return Ware.objects.get_by_code(instance.get("replacement"))


class PickingZoneAddSerializer(Serializer):
    zones_id = ListField(child=CharField())
    zones = SerializerMethodField(read_only=True)

    def validate(self, attrs):
        attrs["zones"] = self.get_zones(attrs)
        return super().validate(attrs)

    def get_zones(self, instance):
        return Zone.objects.filter(pk__in=instance.get("zones_id", [])).order_by(
            "priority"
        )


class AvailableOrderSerializer(Serializer):
    ID = CharField(help_text="Уникальный идентификатор заказа")
    NUMBER = CharField(help_text="Номер заказа")
    createdAt = DateTimeField(help_text="Дата создания (загрузки) заказа.")
    STATUS = CharField(
        help_text="Статус заказа, актуален для заказов интернет магазина и всегда должен быть: DT."
    )
    TIME_SLOTE_START = CharField(help_text="Начало таймслота сборки заказа.")
    TIME_SLOTE_END = CharField(help_text="Окончание таймслота сборки заказа.")
    QUANTITY = IntegerField(help_text="Количество товаров в заказе.")
    available = BooleanField(
        help_text="Флаг доступности заказа для отборки пользователем."
    )
    sourceType = CharField(help_text="Тип источника заказа.")


class ResponseAvailableOrderSerializer(ResponseSerializer):
    class DataSerializer(Serializer):
        orders = AvailableOrderSerializer(many=True)

    data = DataSerializer()  # type: ignore[assignment]


class ResponseCompletedOrdersDataSerializer(Serializer):
    orders = OrderCompactSerializer(many=True)


class ResponseCompletedOrdersSerializer(ResponseSerializer):
    data = ResponseCompletedOrdersDataSerializer()  # type: ignore[assignment]


class ResponsePickingZonesSerializer(ResponseSerializer):
    class ResponsePickingZonesDataSerializer(Serializer):
        zones = ZoneSerializer(many=True)

    data = ResponsePickingZonesDataSerializer()  # type: ignore[assignment]
