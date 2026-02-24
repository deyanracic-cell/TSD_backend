from django.urls import re_path

from .views import HMSAuthUserView


urlpatterns = [
    re_path(r"^user", HMSAuthUserView.as_view({"post": "get_user"})),
    re_path(r"^start-session", HMSAuthUserView.as_view({"post": "start_session"})),
    re_path(r"^end-session", HMSAuthUserView.as_view({"post": "end_session"})),
]
