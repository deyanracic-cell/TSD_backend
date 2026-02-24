from datetime import timedelta, datetime
from typing import Union

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common.notification.notification_service import NotificationService
from common.notification.serializers import NotificationSerializer
from common.utils.responses import custom_response


class NotificationsAPIView(APIView):
    def get(self, request: Request, date: Union[datetime, None] = None) -> Response:
        if not date:
            date = datetime.now() - timedelta(hours=1)

        notifications = NotificationService.get(date)
        serializer = NotificationSerializer(notifications, many=True)

        return custom_response(data={"notifications": serializer.data})
