from typing import ClassVar

from django.http import Http404
from django.utils import timezone
from mongoengine import (
    Document,
    BooleanField,
    IntField,
    QuerySet,
    StringField,
    ReferenceField,
    EmbeddedDocumentListField,
    DateField,
    ValidationError,
)
from mongoengine.errors import DoesNotExist

from e_shop.models import Order, OrderWare


class EditingQuerySet(QuerySet):
    def get_editing_by_user(self, user_id: int):
        return self.filter(user_id=user_id, active=True).first()

    def get_object_or_404(self, pk: str):
        try:
            return OrderEditing.objects.get(pk=pk)
        except (DoesNotExist, ValidationError):
            raise Http404(f"Редактирование заказа не найдено (id={pk}).")


class OrderEditing(Document):
    objects: ClassVar[EditingQuerySet]

    user_id = IntField(required=True)
    order = ReferenceField(
        Order, required=True, help_text="Ссылка на редактируемый заказ."
    )
    date = DateField(required=True, default=timezone.now())
    order_id = StringField(required=True)
    active = BooleanField(default=False, help_text="Признак активности редактирования.")
    original_order_wares = EmbeddedDocumentListField(OrderWare)

    meta = {
        "strict": False,
        "collection": "eshop_order_editing",
        "queryset_class": EditingQuerySet,
    }

    def save(self, *args, **kwargs):
        if not self.pk:
            self.order = Order.objects.get_by_order_id_or_none(kwargs["order_id"])
            self.original_order_wares = self.order.order_wares
        super().save(*args, **kwargs)

    def start(self):
        self.active = True
        self.order.modify(editing=True)
        self.save()

    def end(self):
        self.active = False
        self.order.modify(editing=False)
        self.save()

    def reset(self):
        self.active = False
        self.order.modify(editing=False, order_wares=self.original_order_wares)
        self.save()
