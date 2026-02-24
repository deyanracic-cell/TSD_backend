from django.urls import re_path
from .views import SKUDViewSet, SKUDOrionView


urlpatterns = [
    re_path(r"^guest", SKUDViewSet.as_view({"get": "get_guest"})),
    re_path(r"^set-proxy", SKUDViewSet.as_view({"post": "set_proxy"})),
    re_path(r"^list-period-events", SKUDViewSet.as_view({"get": "list_period_events"})),
    re_path(r"^get-last-data", SKUDViewSet.as_view({"get": "get_last_data"})),
    re_path(r"^list-doors", SKUDViewSet.as_view({"get": "list_doors"})),
    re_path(r"^list-proxy", SKUDViewSet.as_view({"get": "list_proxy"})),
    re_path(r"^get-employees-hours", SKUDViewSet.as_view({"get": "get_hours"})),
    re_path(r"^autocomplete", SKUDViewSet.as_view({"get": "autocomplete"})),
    re_path(
        r"^get-hours-for-direction",
        SKUDViewSet.as_view({"get": "get_hours_for_direction"}),
        name="get-hours-for-direction",
    ),
    re_path(r"^all-proxy", SKUDViewSet.as_view({"get": "get_all_proxy"})),
    re_path(r"^clear-cache", SKUDViewSet.as_view({"get": "clear_cache"})),
    re_path(r"^send-confirmation", SKUDViewSet.as_view({"post": "send_confirmation"})),
    re_path(r"^events_report", SKUDViewSet.as_view({"get": "skud_form"})),
    re_path(r"^result", SKUDViewSet.as_view({"get": "get_skud_events_time"})),
    re_path(
        r"^search-result", SKUDViewSet.as_view({"get": "get_skud_list_proxy_name"})
    ),
    # Views для базы orion
    re_path(r"^get-skud-version", SKUDViewSet.as_view({"get": "get_skud_version"})),
    re_path(
        r"^get-orion-employers", SKUDOrionView.as_view({"get": "get_employee_by_name"})
    ),
]
