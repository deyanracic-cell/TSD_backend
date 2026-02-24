import copy

from decimal import Decimal
from typing import Any, List

from mongoengine import DoesNotExist
from rest_framework.serializers import (
    CharField,
    ChoiceField,
    DecimalField,
    ListField,
    Serializer,
    SerializerMethodField,
    ValidationError,
)
from rest_framework_dataclasses.serializers import DataclassSerializer
from rest_framework_mongoengine.serializers import (
    DocumentSerializer,
    EmbeddedDocumentSerializer,
)

from e_shop.models import Order, Ware, WarePicking
from e_shop.order_returns.dto import OrderReturnSoftChequeProcessing
from e_shop.order_returns.models import (
    OrderReturn,
    OrderReturnItemMark,
    OrderReturnStatus,
)
from e_shop.order_returns.services.order_return_service import OrderReturnService
from hms_auth.models import HMSUser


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


class OrderReturnHeaderSerializer(DocumentSerializer):
    class Meta:
        model = OrderReturn
        fields = (
            "id",
            "status",
            "order",
        )


class ReturnableOrderSerializer(DocumentSerializer):
    wares_count = SerializerMethodField(
        help_text="Количество отобранных товаров в заказе"
    )
    return_status = SerializerMethodField(help_text="Статус возврата")
    order_return = SerializerMethodField(help_text="Идентификатор документа возврата")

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
            "return_status",
            "wares_count",
            "cashbox_doc",
            "order_return",
        )

    def get_wares_count(self, order: Order) -> int:
        return sum(1 for order_ware in order.order_wares if order_ware.ware_pickings)

    def get_return_status(self, order: Order) -> str:
        return_status = OrderReturnStatus.AVAILABLE
        order_return = OrderReturnService.get_active_order_return_by_order_or_none(
            order
        )
        if order_return:
            return_status = order_return.status
        return return_status

    def get_order_return(self, order: Order) -> Any:
        order_return = OrderReturnService.get_active_order_return_by_order_or_none(
            order
        )
        if not order_return:
            return None

        return OrderReturnHeaderSerializer(instance=order_return).data


class ReturnItemMarkSerializer(EmbeddedDocumentSerializer):
    class Meta:
        model = OrderReturnItemMark
        fields = ("mark", "quantity")


class OrderReturnItemSerializer(Serializer):
    id = CharField()
    code = CharField()
    name = CharField()
    price = DecimalField(decimal_places=2, max_digits=10)
    quantity = DecimalField(decimal_places=3, max_digits=10)
    quantity_sold = DecimalField(decimal_places=3, max_digits=10)


class OrderReturnSerializer(DocumentSerializer):
    items = OrderReturnItemSerializer(
        many=True, help_text="Элементы возврата (возвращаемые позиции)."
    )
    order = OrderHeaderSerializer(help_text="Заказ для возврата")

    class Meta:
        model = OrderReturn
        fields = (
            "id",
            "status",
            "reason",
            "created_at",
            "order",
            "items",
        )

    def to_representation(self, instance: OrderReturn) -> dict:
        # Хак, чтобы стандартный обработчик не пытался сериализовать items исходного объекта.
        instance_copy = copy.deepcopy(instance)
        instance_copy.items = []
        data = super().to_representation(instance_copy)

        data["items"] = self._get_picked_items(instance)

        return data

    def _get_picked_items(self, order_return: OrderReturn) -> List[Any]:
        items = [
            self._serialize_picked_ware(order_return, picked_ware)
            for order_ware in order_return.order.order_wares
            for picked_ware in order_ware.ware_pickings
        ]
        return items

    def _serialize_picked_ware(
        self, order_return: OrderReturn, picked_ware: WarePicking
    ):
        return_item = order_return.get_item_by_ware_or_none(picked_ware.ware)
        quantity_returned = return_item.quantity if return_item else Decimal("0.000")

        return {
            "id": str(picked_ware.ware.pk),
            "code": picked_ware.ware.code,
            "barcode": picked_ware.barcode,
            "name": picked_ware.ware.name,
            "price": picked_ware.price,
            "quantity": quantity_returned,
            "quantity_sold": picked_ware.quantity,
            "amount": round(picked_ware.price * picked_ware.quantity, 2),
        }


class UserValidatationMixin:
    """Миксин для проверки существования пользователя id которого передается во входящих данных."""

    def validate_user_id(self, value: int) -> int:
        try:
            HMSUser.objects.get(UserId=int(value))
        except DoesNotExist:
            raise ValidationError(f"Пользователь с id={value} отсутствует в системе.")
        return value

    def _get_user(self, user_id: int) -> HMSUser:
        return HMSUser.objects.get(UserId=int(user_id))


class WareValidationMixin:
    def validate_ware_id(self, value: str) -> str:
        try:
            _ = Ware.objects.get(pk=value)
        except DoesNotExist:
            raise ValidationError(f"Товар с id={value} отсутствует в системе.")
        return value

    def validate_ware_code(self, value: str) -> str:
        try:
            _ = Ware.objects.get(code=value)
        except DoesNotExist:
            raise ValidationError(f"Товар с code={value} отсутствует в системе.")
        return value

    def _get_ware(self, ware_id: str) -> Ware:
        return Ware.objects.get(pk=ware_id)

    def _get_ware_by_code(self, code: str) -> Ware:
        return Ware.objects.get(code=code)


class OrderValidatationMixin:
    """Миксин для проверки существования заказа."""

    def validate_order_id(self, value: str) -> str:
        try:
            _ = self._get_order(value)
        except DoesNotExist:
            raise ValidationError(f"Заказ с id={value} отсутствует в системе.")
        return value

    def _get_order(self, order_pk: str) -> Order:
        return Order.objects.get(pk=str(order_pk))

    def _get_order_return(self, order_pk: str) -> OrderReturn:
        return OrderReturn.objects.get(pk=str(order_pk))


class OrderReturnCreateRequestSerializer(
    Serializer, UserValidatationMixin, OrderValidatationMixin
):
    order_id = CharField(required=True, help_text="Идентификатор возвращаемого заказа.")
    user_id = CharField(
        required=True, help_text="Идентификатор пользователя создающего заказ."
    )

    def to_internal_value(self, data: Any) -> Any:
        instance = super().to_internal_value(data)

        instance["order"] = self._get_order(instance.get("order_id"))
        instance["user"] = self._get_user(instance.get("user_id"))

        return instance

    class Meta:
        fields = (
            "order_id",
            "user_id",
        )


class OrderReturnItemAddRequest(Serializer, UserValidatationMixin, WareValidationMixin):
    ware_code = CharField(required=True, help_text="Код возвращаемого товара.")
    quantity = DecimalField(
        decimal_places=3, max_digits=10, help_text="Количество возвращаемого товара."
    )
    user_id = CharField(
        required=True, help_text="Идентификатор пользователя выполняющего действие."
    )

    def to_internal_value(self, data: Any) -> Any:
        instance = super().to_internal_value(data)

        instance["ware"] = self._get_ware_by_code(instance.get("ware_code"))
        instance["user"] = self._get_user(instance.get("user_id"))

        return instance


class OrderReturnStatusChangeRequestSerializer(Serializer):
    status = ChoiceField(
        required=True,
        choices=OrderReturnStatus.choices(),
        help_text="Новый статус возврата.",
    )

    def to_internal_value(self, data: Any) -> Any:
        instance = super().to_internal_value(data)

        # if instance.get("status") not in OrderReturnStatus:
        #     raise ValidationError("Некорректный статус возврата.")

        return instance

    class Meta:
        fields = ("status",)


class OrderReturnSoftChequeProcessingSerializer(DataclassSerializer):
    class Meta:
        dataclass = OrderReturnSoftChequeProcessing


class OrderReturnNonReturnableItemsSerializer(Serializer):
    codes = ListField(
        child=CharField(),
        help_text="Коды невозвратных товаров.",
    )
