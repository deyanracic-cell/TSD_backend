from typing import Dict

from mongoengine.errors import DoesNotExist
from rest_framework import serializers

from e_shop.models import Box, Order, Ware
from hms_auth.models import HMSUser


class ZonePrioritySerializer(serializers.Serializer):
    id = serializers.CharField()
    priority = serializers.IntegerField()


class ZonesPriorityRequestSerializer(serializers.Serializer):
    zones = ZonePrioritySerializer(many=True)


class ChangeStatusWareSerializer(serializers.Serializer):
    """
    Сериализатор для валидации запроса добавления товара в отборку.
    """

    user_id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    ware_code = serializers.CharField()
    ware_barcode = serializers.CharField()
    status = serializers.IntegerField()
    count = serializers.DecimalField(max_digits=12, decimal_places=3)
    site = serializers.DictField()
    box_barcode = serializers.CharField()


class AddWareMarkSerializer(serializers.Serializer):
    """
    Сериализатор для валидации запроса добавления маркируемого товара в отборку.
    """

    user_id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    ware_code = serializers.CharField()
    ware_barcode = serializers.CharField(allow_blank=True)
    box_barcode = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    mark = serializers.CharField()
    mark_type = serializers.CharField()


class PickingWareAddSerializer(serializers.Serializer):
    """Сериализатор входящих данных в метод добавления товара в отборку."""

    id = serializers.CharField(
        help_text="Идентификатор заказа для которого отобран товар."
    )
    box_barcode = serializers.CharField(
        help_text="Штрихкод коробки, в которую добавляется товар."
    )
    ware_code = serializers.CharField(help_text="Код товара")
    ware_barcode = serializers.CharField(help_text="Штрихкод товара")
    quantity = serializers.DecimalField(
        max_digits=10,
        decimal_places=3,
        help_text="Количество товара или его вес.",
    )

    mark = serializers.CharField(
        allow_blank=True, help_text="Марка честного знака для маркируемого товара."
    )
    mark_type = serializers.CharField(
        allow_blank=True, help_text="Тип марки честного знака."
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs["order"] = _get_order_or_exception(attrs["id"])

        return attrs


class PickingWareReplaceSerializer(serializers.Serializer):
    """Сериализатор входящих данных в метод замены товара отборки."""

    id = serializers.CharField(
        help_text="Идентификатор заказа для которого отобран товар."
    )
    box_barcode = serializers.CharField(
        help_text="Штрихкод коробки в которой выполняется замена товара."
    )
    ware_code = serializers.CharField(help_text="Код заменяемого товара.")

    # Данные о товаре замене.
    replace_ware_code = serializers.CharField(help_text="Код товара замены.")
    replace_ware_barcode = serializers.CharField(
        allow_blank=True, help_text="Штрихкод товара замены"
    )

    mark = serializers.CharField(
        allow_blank=True, help_text="Марка товара замены (для товаров ЧЗ)."
    )
    mark_type = serializers.CharField(
        allow_blank=True, help_text="Тип марки товара зменя (для товаров ЧЗ)"
    )

    quantity = serializers.DecimalField(
        max_digits=10,
        decimal_places=3,
        help_text="Количество отобранного товара замены.",
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs["order"] = _get_order_or_exception(attrs["id"])

        return attrs


class PickingCreateOrderBoxSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="Уникальный идентификатор заказа.")
    box_barcode = serializers.CharField(help_text="Штрих-код коробки.")

    def validate(self, attrs):
        attrs = super().validate(attrs)

        id = attrs.get("id")
        box_barcode = attrs.get("box_barcode")

        attrs["order"] = _get_order_or_exception(id)
        attrs["box"] = Box.objects.get_or_create(barcode=box_barcode)

        return attrs


class PickingCreateSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(
        min_value=1,
        help_text="Идентификатор пользователя для которого создается отборка.",
    )
    orders: serializers.ListSerializer = serializers.ListSerializer(
        child=PickingCreateOrderBoxSerializer(),
        min_length=1,
        help_text="Список заказов для отборки (должен содержать хотя бы один элемент).",
    )

    def validate(self, attrs: dict) -> dict:
        user_id = attrs.get("user_id")
        if user_id is None:
            raise serializers.ValidationError("Не указан user_id")
        attrs["user"] = HMSUser.objects.get(UserId=int(user_id))

        return super().validate(attrs)


class PickingWareResetSerailzer(serializers.Serializer):
    id = serializers.CharField(help_text="Уникальный идентификатор заказа.")
    ware_code = serializers.CharField(
        help_text="Код товара, для которого выполняется сброс данных отборки."
    )

    def validate(self, attrs: Dict) -> Dict:
        ware_code = attrs.get("ware_code")
        if ware_code is None:
            raise serializers.ValidationError("Не указан ware_code")
        attrs["order"] = _get_order_or_exception(attrs["id"])
        attrs["ware"] = Ware.objects.get_by_code(ware_code)

        return super().validate(attrs)


class PrepareOrderRequestSerializer(serializers.Serializer):
    """Сериализатор запроса на завершение комплектации заказа."""

    user_id = serializers.IntegerField(
        min_value=1,
        help_text="Идентификатор пользователя для которого создается отборка.",
    )
    order_id = serializers.CharField(help_text="Уникальный идентификатор заказа.")

    def validate(self, attrs: Dict) -> Dict:
        attrs["order"] = _get_order_or_exception(attrs["order_id"])
        attrs["user"] = HMSUser.objects.get(UserId=attrs.get("user_id"))

        return super().validate(attrs)


class OrderIssueRequestSerializer(serializers.Serializer):
    user_id = serializers.CharField()


def _get_order_or_exception(order_pk: str) -> Order:
    try:
        order = Order.objects.get(pk=order_pk)
    except DoesNotExist:
        raise serializers.ValidationError(
            f"Заказ с указанным ID({order_pk}) не существует."
        )

    return order
