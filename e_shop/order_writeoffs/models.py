import enum
from decimal import Decimal
from typing import Any, ClassVar, Dict, List, Tuple, Union, Optional

import mongoengine
from django.utils import timezone
from mongoengine import Document, EmbeddedDocument, fields

from e_shop.models import Ware, OrderWare
from e_shop.order_writeoffs.choices import (
    ReasonChoices,
    WriteOffTypeChoices,
    WriteOffSourceChoices,
)
from hms_auth.models import HMSUser


class OrderWriteOffStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    IN_WORK = "IN WORK"
    PROCESSING = "PROCESSING"
    CANCELED = "CANCELED"
    ERROR = "ERROR"
    DONE = "DONE"

    @classmethod
    def choices(cls) -> Tuple[Any, ...]:
        return tuple((i.value, i.name) for i in cls)


class OrderWriteOffItemMark(EmbeddedDocument):
    """Марки товара отборки."""

    mark = fields.StringField()
    quantity = fields.DecimalField(precision=3)


class OrderWriteOffItem(EmbeddedDocument):
    ware = fields.ReferenceField(Ware, help_text="Ссылка на списываемый товар.")
    quantity = fields.DecimalField(help_text="Количество списываемого товара.")
    marks = fields.EmbeddedDocumentListField(
        OrderWriteOffItemMark, help_text="Марки товара."
    )
    date_manufacture = fields.DateField(
        verbose_name="Дата изготовления", required=False, default=None
    )


class OrderWriteOff(Document):
    objects: ClassVar[mongoengine.QuerySet]

    order_return = fields.ReferenceField(
        "OrderReturn", help_text="Ссылка на заказ, к которому относится списание."
    )
    status = fields.EnumField(OrderWriteOffStatus, required=False, default=None)
    reason = fields.StringField(
        help_text="Причина списания товаров.",
        choices=ReasonChoices.CHOICES,
        default=ReasonChoices.EXPIRATION_DATE,
        required=False,
    )
    type = fields.StringField(
        help_text="Тип списания товаров.",
        choices=WriteOffTypeChoices.CHOICES,
        default=WriteOffTypeChoices.DEFECTIVE_AS_LOSSES,
        required=False,
    )
    source = fields.StringField(
        help_text="Источник списания товаров.",
        choices=WriteOffSourceChoices.CHOICES,
        default=WriteOffSourceChoices.E_SHOP,
        required=False,
    )
    items = fields.EmbeddedDocumentListField(
        OrderWriteOffItem, help_text="Список списанных товаров."
    )
    user = fields.ReferenceField(
        HMSUser, help_text="Пользователь редактирующий списание."
    )
    created_at = fields.DateTimeField(
        default=timezone.now, verbose_name="Дата создания"
    )
    comment = fields.StringField(
        max_length=500, help_text="Комментарий", required=False, default=""
    )

    _logs = fields.ListField(
        fields.StringField(), verbose_name="Логи жизненного цикла заказа"
    )

    meta = {
        "strict": False,
        "collection": "eshop_order_write_off",
        "indexes": [
            {"fields": ["order_return"]},
        ],
    }

    def save(self, *args: List[Any], **kwargs: Dict[Any, Any]) -> "OrderWriteOff":  # type: ignore[override]
        if self.pk is None:
            self._add_log(f"Создание документа (пользователь: {self.user.UserName}).")
        return super().save(*args, **kwargs)  # type: ignore[arg-type]

    def get_item_by_ware_or_none(self, ware: Ware) -> Union[OrderWriteOffItem, None]:
        return next((item for item in self.items if item.ware == ware), None)

    def get_order_ware_by_ware_or_none(self, ware: Ware) -> Union[OrderWare, None]:
        return next(
            (item for item in self.order_return.order.order_wares if item.ware == ware),
            None,
        )

    def add_or_update_item(
        self, ware: Ware, quantity: Decimal, date_manufacture
    ) -> OrderWriteOffItem:
        item = self.get_item_by_ware_or_none(ware)
        if item is None:
            item = OrderWriteOffItem(
                ware=ware, quantity=quantity, date_manufacture=date_manufacture
            )
            self.items.append(item)

        if quantity:
            item.quantity = quantity
        item.date_manufacture = date_manufacture
        return item

    def update_item(self, ware: Ware, date_manufacture) -> OrderWriteOffItem:
        item = self.get_item_by_ware_or_none(ware)
        if item is None:
            raise Exception(f"Не найден товар: {ware}")
        item.date_manufacture = date_manufacture
        return item

    def _add_log(self, msg: str) -> None:
        """Добавляет сообщение в лог объект."""
        current_time = timezone.now().isoformat()
        formatted_msg = f"{current_time} - {msg}"
        self._logs.append(formatted_msg)

    def get_1s_data(self):
        """
        Документ «Акт списания» эл вид. должен содержать след. информацию
            Пока ИМ не перенесен в отдельное подразделение магазин списания всегда будет С1
            Организация = магазину возврата
            Подразделение = магазину возврата
            Склад = магазину возврата
        """
        return {
            "write_off_id": str(self.id),  # Номер
            "created_at": self.created_at.strftime("%m.%d.%Y"),  # дата списания;
            "organization_name": "",  # Наименование организации;
            "department_name": "",  # Наименование подразделения;
            "warehouse_name": "",  # Наименование склада;
            "type": self.type,  # Вид списания (статья списания);
            "reason": self.reason,  # Причина списания;
            "source": self.source,  # Источник;
            "comment": self.comment,  # Комментарии;
            "items": self.get_items_for_1c(),  # Номенклатура списываемой продукции;
        }

    def _get_items(self) -> List[Any]:
        serialized_items = []
        for item in self.items:
            order_ware: Optional[OrderWare] = self.get_order_ware_by_ware_or_none(
                item.ware
            )
            if order_ware is None:
                raise Exception(f"Не найден товар: {item.ware}")
            quantity_write_off = item.quantity if item else Decimal("0.000")
            serialized_items.append(
                {
                    "id": str(item.ware.pk),
                    "code": item.ware.code,
                    "name": item.ware.name,
                    "price": order_ware.price,
                    "quantity": quantity_write_off,
                    "quantity_sold": order_ware.order,
                    "date_manufacture": item.date_manufacture if item else None,
                }
            )
        return serialized_items

    def get_items_for_1c(self) -> List[Any]:
        """
        Номенклатура списываемой продукции;
        """
        serialized_items = []
        for item in self.items:
            order_ware: Optional[OrderWare] = self.get_order_ware_by_ware_or_none(
                item.ware
            )
            quantity_write_off = item.quantity if item else Decimal("0.000")
            if order_ware is None:
                raise Exception(f"Не найден товар: {item.ware}")
            serialized_items.append(
                {
                    "id": str(item.ware.pk),
                    "code": item.ware.code,
                    "name": item.ware.name,
                    "price": str(order_ware.price),  # Цена за единицу измерения;
                    "sum": str(order_ware.price * quantity_write_off),  # Сумма, в руб.;
                    "vat": item.ware.vat,  # НДС, в %;
                    "measure": order_ware.measure,  # Единица измерения;
                    "quantity": str(
                        quantity_write_off
                    ),  # Количество списываемого товара;
                    "date_manufacture": item.date_manufacture.strftime("%m.%d.%Y")
                    if item
                    else None,
                    # Коэффициент измерения;
                    # Комиссия;
                }
            )
        return serialized_items

    def status_event(self, new_status, old_status):
        if new_status == old_status:
            return
        if new_status == OrderWriteOffStatus.PROCESSING:
            # запуск процесса отправки в 1с
            ...
