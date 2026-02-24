import dataclasses
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, NewType, Optional

from django.utils.timezone import now
from common.cashbox.helpers import end_of_day, start_of_day
from rest_framework.fields import DecimalField

from e_shop.models import OrderSourceTypes

from .enums import (
    DeliveryMethods,
    PaymentMethods,
    ReplacementMethods,
    OrderStatus,
    OrderProcessingStatus,
)


def blank_str_field(default: str = "") -> Any:
    """
    A reusable blank-string field with allow_blank=True in the DRF serializer.
    """
    return dataclasses.field(
        default=default, metadata={"serializer_kwargs": {"allow_blank": True}}
    )


def decimal_field(
    *, max_digits: int = 10, decimal_places: int = 5, allow_null: bool = False
) -> Any:
    """
    Attach DecimalField metadata so DataclassSerializer will render a DecimalField.
    """
    return dataclasses.field(
        default=None,
        metadata={
            "serializer_class": DecimalField,
            "serializer_kwargs": {
                "max_digits": max_digits,
                "decimal_places": decimal_places,
                **({"allow_null": True} if allow_null else {}),
            },
        },
    )


PaymentRecordId = NewType("PaymentRecordId", str)
PaymentRecordExternalId = NewType("PaymentRecordExternalId", str)


@dataclasses.dataclass
class User:
    id: str
    phone: str
    name: Optional[str] = blank_str_field()
    email: Optional[str] = blank_str_field()


@dataclasses.dataclass
class OrderTimeSlot:
    date: str
    begin: str
    end: str

    def to_datetime(self) -> dict:
        start = datetime.strptime(f"{self.date} {self.begin}", "%Y-%m-%d %H:%M:%S")
        end = datetime.strptime(f"{self.date} {self.end}", "%Y-%m-%d %H:%M:%S")
        if end < start:
            raise ValueError(
                f"Некорректный timeslot: конец < начало (Start: {start}, End: {end})"
            )
        return {"start": start, "end": end}


@dataclasses.dataclass
class OrderProductBaseModel:
    id: str
    code: str
    name: str
    quantity: Optional[Decimal] = decimal_field()
    price: Optional[Decimal] = decimal_field()
    image: Optional[str] = blank_str_field()


@dataclasses.dataclass
class OrderProduct(OrderProductBaseModel):
    discount_price: Optional[Decimal] = decimal_field()
    amount: Optional[Decimal] = decimal_field()
    bonus_amount: Optional[Decimal] = decimal_field(allow_null=True)
    required: bool = False
    original: Optional[OrderProductBaseModel] = None
    replacement: List[OrderProductBaseModel] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class BaseOrder:
    id: str
    source_type: OrderSourceTypes
    number: str
    user: User
    shop_id: str
    products: List[OrderProduct]

    timeslot: OrderTimeSlot
    delivery_method: DeliveryMethods
    delivery_price: Decimal
    service_price: Decimal

    payment_method: PaymentMethods
    replacement_method: ReplacementMethods

    total_price: Optional[Decimal]

    def get_timeslot(self) -> Dict[str, datetime]:
        if self.timeslot:
            return self.timeslot.to_datetime()
        return {"start": start_of_day(now()), "end": end_of_day(now())}

    def get_product_by_code_or_none(self, code: str) -> Optional[OrderProduct]:
        return next((p for p in self.products if p.code == code), None)


@dataclasses.dataclass
class LoyalityOrder(BaseOrder):
    bonuses: int
    status: OrderStatus
    next_status: Optional[str] = blank_str_field()
    next_status_processing: Optional[OrderProcessingStatus] = blank_str_field()
    next_status_message: Optional[str] = blank_str_field()
    status_message: Optional[str] = blank_str_field()

    address: Optional[str] = blank_str_field()
    leave_it_at_door: Optional[bool] = True
    comment: str = dataclasses.field(
        default="", metadata={"serializer_kwargs": {"allow_blank": True}}
    )


@dataclasses.dataclass
class PickedProduct:
    code: str
    quantity: Decimal
    original: str
    marks: List[str]


@dataclasses.dataclass
class ExchangeMessagePicker:
    """
    Сборщик заказа.

    Атрибуты:
        picker_id (str): ID сборщика.
        fio (str): ФИО сборщика.
    """

    picker_id: str
    fio: str


@dataclasses.dataclass
class ExchangeMessagePickedOrder:
    """
    Результат отборки заказа.

    Атрибуты:
        order_id (str): Код заказа для которого выполнена отборка.
        products (List[PickedProduct]): Список отобранных товаров.
        picker (Optional[ExchangeMessagePicker]): Информация о сборщике.
    """

    order_id: str
    products: List[PickedProduct]
    picker: Optional[ExchangeMessagePicker] = None


@dataclasses.dataclass
class PickedOrder:
    order_id: str
    products: List[PickedProduct]
    picker: Optional[ExchangeMessagePicker] = None
