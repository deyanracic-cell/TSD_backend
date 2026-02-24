# -*- coding: utf-8 -*-

from django.urls import re_path
from .views import SoftChequesView

urlpatterns = [
    re_path(r"print", SoftChequesView.as_view({"get": "printing"})),
]
