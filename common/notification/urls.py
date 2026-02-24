from django.urls import path, register_converter

from common.converters import DateConverter
from common.notification.views import NotificationsAPIView

register_converter(DateConverter, "date")


urlpatterns = [
    path("", NotificationsAPIView.as_view(), name="new_notifications"),
    path(
        "<date:date>/",
        NotificationsAPIView.as_view(),
        name="new_notifications_with_date",
    ),
]
