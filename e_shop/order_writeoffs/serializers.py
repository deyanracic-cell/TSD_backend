from typing import Any

from rest_framework.serializers import (
    CharField,
    DecimalField,
    Serializer,
    ChoiceField,
    SerializerMethodField,
    DateField,
)
from rest_framework_mongoengine.serializers import DocumentSerializer

from e_shop.models import Order
from e_shop.order_returns.models import OrderReturn
from e_shop.order_returns.serializers import (
    UserValidatationMixin,
    OrderValidatationMixin,
    WareValidationMixin,
)
from e_shop.order_writeoffs.models import OrderWriteOff, OrderWriteOffStatus


class OrderHeaderSerializer(DocumentSerializer):
    class Meta:
        model = Order
        fields = (
            "id",
            "number",
            "order_id",
            "time_slot",
            "status",
            "assembled",
            "cashbox_doc",
        )


class OrderWriteOffItemSerializer(Serializer):
    id = CharField()
    code = CharField()
    name = CharField()
    price = DecimalField(decimal_places=2, max_digits=10)
    quantity = DecimalField(decimal_places=3, max_digits=10)
    quantity_sold = DecimalField(decimal_places=3, max_digits=10)
    date_manufacture = DateField(required=False)


class OrderWriteOffSerializer(DocumentSerializer):
    items = OrderWriteOffItemSerializer(
        many=True,
        help_text="Элементы возврата (возвращаемые позиции).",
        source="_get_items",
    )
    order = OrderHeaderSerializer(
        help_text="Заказ для возврата", source="order_return.order"
    )
    reason_display = CharField(read_only=True, source="get_reason_display")
    type_display = CharField(read_only=True, source="get_type_display")
    source_display = CharField(read_only=True, source="get_source_display")

    class Meta:
        model = OrderWriteOff
        fields = (
            "id",
            "status",
            "reason",
            "reason_display",
            "type",
            "type_display",
            "source",
            "source_display",
            "created_at",
            "comment",
            "order",
            "items",
        )


class OrderWriteOffCreateRequestSerializer(
    Serializer, UserValidatationMixin, OrderValidatationMixin
):
    order_return_id = CharField(
        required=True, help_text="Идентификатор возвращаемого заказа."
    )
    user_id = CharField(
        required=True, help_text="Идентификатор пользователя создающего заказ."
    )

    def to_internal_value(self, data: Any) -> Any:
        instance = super().to_internal_value(data)

        instance["order_return"] = self._get_order_return(
            instance.get("order_return_id")
        )
        instance["user"] = self._get_user(instance.get("user_id"))

        return instance

    class Meta:
        fields = ("order_return_id", "user_id")


class OrderWriteOffChangeRequestSerializer(DocumentSerializer):
    status = ChoiceField(
        required=True,
        choices=OrderWriteOffStatus.choices(),
        help_text="Новый статус возврата.",
    )
    comment = CharField(required=True, help_text="Комментарий")

    class Meta:
        model = OrderWriteOff
        fields = ("status", "comment", "reason", "source")

    def update(self, instance: OrderWriteOff, validated_data):
        old_status = instance.status
        status = validated_data.get("status")
        super().update(instance, validated_data)
        instance.status_event(new_status=status, old_status=old_status)
        return instance


class OrderWriteOffItemAddRequest(
    Serializer, UserValidatationMixin, WareValidationMixin
):
    ware_code = CharField(required=True, help_text="Код возвращаемого товара.")
    quantity = DecimalField(
        decimal_places=3, max_digits=10, help_text="Количество возвращаемого товара."
    )
    user_id = CharField(
        required=True, help_text="Идентификатор пользователя выполняющего действие."
    )
    date_manufacture = DateField(required=False, allow_null=True)

    def to_internal_value(self, data: Any) -> Any:
        instance = super().to_internal_value(data)

        instance["ware"] = self._get_ware_by_code(instance.get("ware_code"))
        instance["user"] = self._get_user(instance.get("user_id"))

        return instance


class OrderWriteOffStatusChangeRequestSerializer(Serializer):
    status = ChoiceField(
        required=True,
        choices=OrderWriteOffStatus.choices(),
        help_text="Новый статус возврата.",
    )

    def to_internal_value(self, data: Any) -> Any:
        instance = super().to_internal_value(data)

        # if instance.get("status") not in OrderReturnStatus:
        #     raise ValidationError("Некорректный статус возврата.")

        return instance

    class Meta:
        fields = ("status",)


class OrderWriteOffHeaderSerializer(DocumentSerializer):
    class Meta:
        model = OrderWriteOff
        fields = (
            "id",
            "status",
            "order_return",
        )


class OrderSerializer(DocumentSerializer):
    wares_count = SerializerMethodField(
        help_text="Количество отобранных товаров в заказе"
    )

    class Meta:
        model = Order
        fields = (
            "id",
            "number",
            "order_id",
            "time_slot",
            "status",
            "assembled",
            "total",
            "wares_count",
            "cashbox_doc",
        )

    def get_wares_count(self, order: Order) -> int:
        return sum(1 for order_ware in order.order_wares if order_ware.ware_pickings)


class ReturnedOrderSerializer(DocumentSerializer):
    order = OrderSerializer(help_text="Заказ")
    order_write_off = OrderWriteOffHeaderSerializer(help_text="Акт списания")
    write_off_status = CharField(help_text="Статус возврата")

    class Meta:
        model = OrderReturn
        fields = ("id", "order", "created_at", "order_write_off", "write_off_status")
