from datetime import datetime, timedelta
from typing import Any, List, Union

from django.utils import timezone

from common.notification.models import Notification


class NotificationService:
    @staticmethod
    def send(data: Any) -> None:
        pass

    @staticmethod
    def get(start_date: Union[datetime, None] = None) -> List[Notification]:
        if start_date is None:
            start_date = timezone.now() - timedelta(days=1)

        notifications = []
        notifications += NotificationService.get_new_orders_notifications(start_date)
        return notifications

    @staticmethod
    def get_new_orders_notifications(start_date: datetime) -> List[Notification]:
        """Уведомления о новых заказах появившихся с указанной даты."""
        notifications = Notification.objects.filter(timestamp__gte=start_date)

        return list(notifications)
