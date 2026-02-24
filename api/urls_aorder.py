from django.urls import re_path
from api.aorder import Aorder


urlpatterns = [
    re_path(r"", Aorder.as_view({"get": "get", "post": "post"})),
]
