import enum
from datetime import datetime

from decimal import Decimal
from typing import Any, ClassVar, Dict, List, Optional, Tuple, Type, Union

from django.utils import timezone
from mongoengine import Document, EmbeddedDocument, fields, queryset, Q, DoesNotExist

from common import helpers
from e_shop.models import WarePickingMark, OrderCheque
from e_shop.models import Order, Ware
from e_shop.order_writeoffs.models import OrderWriteOffStatus, OrderWriteOff
from hms_auth.models import HMSUser


class OrderReturnStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    PROCESSING = "PROCESSING"
    PAUSE = "PAUSE"
    CANCELED = "CANCELED"
    ERROR = "ERROR"
    DONE = "DONE"
    PAYMENT_PROCESSING = "PAYMENT_PROCESSING"

    @classmethod
    def choices(cls) -> Tuple[Any, ...]:
        return tuple((i.value, i.name) for i in cls)


class OrderReturnItemMark(EmbeddedDocument):
    """Марки товара отборки."""

    mark = fields.StringField()
    quantity = fields.DecimalField(precision=3)


class OrderReturnItem(EmbeddedDocument):
    ware = fields.ReferenceField(Ware, help_text="Ссылка на возвращаемый товар.")
    quantity = fields.DecimalField(help_text="Количество возвращаемого товара.")
    marks = fields.EmbeddedDocumentListField(
        OrderReturnItemMark, help_text="Марки товара."
    )


class OrderReturnQuerySet(queryset.QuerySet):
    def get_finished(self):
        available_status = (
            OrderWriteOffStatus.AVAILABLE,
            OrderWriteOffStatus.IN_WORK,
        )
        write_offs = OrderWriteOff.objects.filter(status__in=available_status)
        return self.filter(
            Q(status=OrderReturnStatus.DONE)
            & (Q(order_write_off__exists=False) | Q(order_write_off__in=write_offs))
        ).order_by("-created_at")

    def get_orders(self):
        orders = list(self.values_list("order"))
        ids = [order.id for order in orders]
        qs = Order.objects.filter(id__in=ids)
        return qs

    def get_by_order_id(self, order_id: str):
        try:
            order_return = OrderReturn.objects.get(order_id=order_id)
        except OrderReturn.DoesNotExist:
            raise DoesNotExist

        return order_return

    def get_orders_by_day(self, date: datetime) -> List["OrderReturn"]:
        date_start, date_end = helpers.create_date_range_for_day(date)
        return OrderReturn.objects.filter(
            created_at__gte=date_start, created_at__lte=date_end
        )


class OrderReturn(Document):
    objects: ClassVar[OrderReturnQuerySet]
    DoesNotExist: ClassVar[Type[DoesNotExist]]
    order = fields.ReferenceField(
        Order, help_text="Ссылка на заказ, к которому относится возврат."
    )
    order_id = fields.StringField(help_text="Идентификатор заказа")
    status = fields.EnumField(OrderReturnStatus, required=False, default=None)
    reason = fields.StringField(help_text="Причина возврата товаров.")
    items = fields.EmbeddedDocumentListField(
        OrderReturnItem, help_text="Список возвращаемых товаров."
    )
    user = fields.ReferenceField(
        HMSUser, help_text="Пользователь редактирующий возврат."
    )
    created_at = fields.DateTimeField(
        default=timezone.now, verbose_name="Дата создания"
    )
    order_write_off = fields.ReferenceField(
        "OrderWriteOff", help_text="Акт списания", null=True, default=None
    )
    cashbox_doc_id = fields.StringField(help_text="Идентификатор задачи фискализации")
    cashbox_cheque = fields.ReferenceField(
        OrderCheque, null=True, verbose_name="Чек созданный по заказу"
    )

    _logs = fields.ListField(
        fields.StringField(), verbose_name="Логи жизненного цикла заказа"
    )

    meta = {
        "queryset_class": OrderReturnQuerySet,
        "strict": False,
        "collection": "eshop_order_return",
        "indexes": ["#order_id"],
    }

    def __str__(self):
        return repr(self)

    def __repr__(self):
        return f"Order return by Order(order_id={self.order_id}, number={self.order.number})"

    def save(self, *args: List[Any], **kwargs: Dict[Any, Any]) -> "OrderReturn":  # type: ignore[override]
        if self.pk is None:
            self._add_log(f"Создание документа (пользователь: {self.user.UserName}).")
        return super().save(*args, **kwargs)  # type: ignore[arg-type]

    def get_item_by_ware_or_none(self, ware: Ware) -> Union[OrderReturnItem, None]:
        return next((item for item in self.items if item.ware == ware), None)

    def add_or_update_item(
        self, ware: Ware, quantity: Decimal, mark: Optional[WarePickingMark]
    ) -> OrderReturnItem:
        item = self.get_item_by_ware_or_none(ware)
        if item is None:
            item = OrderReturnItem(ware=ware, quantity=quantity)
            self.items.append(item)

        item.quantity = quantity
        if mark is not None:
            item.marks.append(
                OrderReturnItemMark(mark=mark.mark, quantity=mark.quantity)
            )

        return item

    def _add_log(self, msg: str) -> None:
        """Добавляет сообщение в лог объект."""
        current_time = timezone.now().isoformat()
        formatted_msg = f"{current_time} - {msg}"
        self._logs.append(formatted_msg)

    def write_off_status(self) -> str:
        status: OrderWriteOffStatus = OrderWriteOffStatus.AVAILABLE
        if self.order_write_off:
            status = self.order_write_off.status
        return status.value
