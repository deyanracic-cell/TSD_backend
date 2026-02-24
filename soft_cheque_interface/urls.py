from django.urls import re_path
from .views import SCIInterfaceView, SCIPublicView, SCIUserView


urlpatterns = [
    re_path(r"^user", SCIPublicView.as_view({"post": "create_user"})),
    re_path(r"^wares", SCIPublicView.as_view({"get": "get_wares"})),
    re_path(
        r"^interface/ware/unit", SCIInterfaceView.as_view({"post": "change_ware_unit"})
    ),
    re_path(
        r"^interface/ware",
        SCIInterfaceView.as_view({"put": "add_ware", "delete": "remove_ware"}),
    ),
    re_path(
        r"^interface/action",
        SCIInterfaceView.as_view(
            {"post": "get_interface", "delete": "remove_interface"}
        ),
    ),
    re_path(
        r"^interface/user",
        SCIInterfaceView.as_view(
            {"put": "add_interface_user", "delete": "remove_interface_user"}
        ),
    ),
    re_path(r"^interface/cheque", SCIInterfaceView.as_view({"post": "create_cheque"})),
    re_path(r"^interfaces", SCIPublicView.as_view({"get": "get_interfaces"})),
    re_path(r"^interface", SCIUserView.as_view({"post": "create_interface"})),
    re_path(r"^units", SCIPublicView.as_view({"get": "get_units"})),
    re_path(
        r"^unit", SCIPublicView.as_view({"post": "add_unit", "delete": "remove_unit"})
    ),
]
