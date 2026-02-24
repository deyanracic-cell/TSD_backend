import enum
from typing import List, ClassVar

from django.utils import timezone
from datetime import datetime

import mongoengine

from common import helpers


class ActivityType(enum.Enum):
    SESSION = "SESSION"
    PICKING = "PICKING"


class HMSUserActivityQuerySet(mongoengine.QuerySet):
    def activity_by_day(self, day: datetime) -> List["HMSUserActivity"]:
        date_start, date_end = helpers.create_date_range_for_day(day)
        return HMSUserActivity.objects.filter(
            start__gte=date_start, start__lte=date_end, end__ne=None
        )


class HMSUserActivity(mongoengine.Document):
    """
    Активность пользователя.
    Фиксируется время начала и время окончания того или иного действия
    """

    objects: ClassVar[HMSUserActivityQuerySet]
    meta = {
        "strict": False,
        "collection": "hms_user_activity",
        "queryset_class": HMSUserActivityQuerySet,
    }

    user_id = mongoengine.IntField(required=True)
    start = mongoengine.DateTimeField(null=True, default=None)
    end = mongoengine.DateTimeField(null=True, default=None)
    type = mongoengine.EnumField(ActivityType)
    object_id = mongoengine.StringField(
        null=True,
        default=None,
    )

    @staticmethod
    def start_activity(
        user_id: int, activity_type: ActivityType, object_id: str
    ) -> None:
        user_activity = HMSUserActivity.objects.create(
            user_id=user_id,
            type=activity_type,
            start=timezone.now(),
            object_id=object_id,
        )

        user_activity.save()

    @staticmethod
    def end_activity(user_id: int, activity_type: ActivityType, object_id: str) -> None:
        user_activity = HMSUserActivity.objects.filter(
            user_id=user_id,
            type=activity_type,
            object_id=object_id,
        ).first()

        if user_activity:
            user_activity.update(end=timezone.now())
