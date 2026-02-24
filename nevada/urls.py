# -*- coding: utf-8 -*-
import debug_toolbar

from django.conf.urls import include
from django.contrib import admin
from django.urls import path, re_path
from django.views.generic import TemplateView
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from common.views import DebuggerViewSet, ErrorLogViewSet

admin.autodiscover()


def trigger_error(request):
    a = 1
    b = 0
    division_by_zero = a / b  # noqa: F841


urlpatterns = [
    re_path(r"^admin-panel/", admin.site.urls),
    path("api/glitchtip-debug/", trigger_error),
    # Swagger-ui
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/schema/swagger-ui/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/schema/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
    re_path(r"^__debug__/", include(debug_toolbar.urls)),
    re_path(r"^$", TemplateView.as_view(template_name="index.html")),
    # API
    re_path(r"^api/", include("api.urls")),
    re_path(
        r"^api/picking-good/",
        include(("picking_goods.urls", "picking_goods"), namespace="picking-good"),
    ),
    re_path(r"^api/skud/", include(("skud.urls", "skud"), namespace="skud")),
    re_path(r"^api/e-shop/", include(("e_shop.urls", "e_shop"), namespace="e-shop")),
    re_path(
        r"^api/soft-cheques/",
        include(("soft_cheques.urls", "soft_cheques"), namespace="soft_cheques"),
    ),
    re_path(r"^aorder", include(("api.urls_aorder", "api"))),
    re_path(r"^api/logs/$", DebuggerViewSet.as_view({"get": "hms_logs"})),
    re_path(
        r"^api/logs/nginx-access$", DebuggerViewSet.as_view({"get": "nginx_access_log"})
    ),
    re_path(
        r"^api/logs/nginx-error$", DebuggerViewSet.as_view({"get": "nginx_error_log"})
    ),
    re_path(r"^api/test-databases", DebuggerViewSet.as_view({"get": "test_databases"})),
    re_path(r"^api/error/$", ErrorLogViewSet.as_view({"post": "log_error"})),
    re_path(r"^api/error/expire$", ErrorLogViewSet.as_view({"get": "log_expire"})),
    re_path(
        r"^api/soft-cheque-interface/",
        include(
            ("soft_cheque_interface.urls", "soft_cheque_interface"), namespace="sci"
        ),
    ),
    re_path(
        r"^api/hms-auth/", include(("hms_auth.urls", "hms_auth"), namespace="hms_auth")
    ),
    # API: Notifications
    re_path(
        r"^api/notifications/",
        include(("common.notification.urls", "common"), namespace="notification"),
    ),
]
