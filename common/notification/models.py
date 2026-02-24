from enum import Enum
from typing import ClassVar

import mongoengine

from django.utils import timezone
from mongoengine import DateTimeField, Document, DynamicField, EnumField, StringField


class NotificationType(str, Enum):
    NEW_ORDER = "NEW_ORDER"


class Notification(Document):
    """Уведомление"""

    objects: ClassVar[mongoengine.QuerySet]

    type = EnumField(NotificationType, required=True, default=None)
    title = StringField()
    message = StringField()
    timestamp = DateTimeField(default=timezone.now, verbose_name="Дата создания")
    payload = DynamicField(
        default={}, required=False, verbose_name="Произвольные данные уведомления."
    )

    meta = {
        "strict": False,
        "collection": "common_notifications",
        # "queryset_class": NotificationManager,
        "indexes": [
            "#timestamp",
        ],
    }
