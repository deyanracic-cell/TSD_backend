from django.urls import re_path
from skud.views import SKUDViewSet
from api.views import (
    AppSettings,
    ShopSet,
    CashInfoViewSet,
    CheckViewSet,
    PrivateTradeMark,
    TestTask,
)

urlpatterns = [
    re_path(r"^app/settings$", AppSettings.as_view()),
    re_path(
        r"^buyer-info/(?P<barcode>[\w]+)$", CashInfoViewSet.as_view({"get": "get_info"})
    ),
    re_path(
        r"^ware-info/(?P<barcode>[\w]+)$", CashInfoViewSet.as_view({"get": "ware_info"})
    ),
    # Workers tracking current
    re_path(r"^workers-info/getskud$", SKUDViewSet.as_view({"get": "get_last_data"})),
    re_path(
        r"^workers-tracking/skudperiodevents",
        SKUDViewSet.as_view({"get": "list_period_events"}),
    ),
    re_path(r"^scud/doors", SKUDViewSet.as_view({"get": "list_doors"})),
    re_path(r"^scud/proxy", SKUDViewSet.as_view({"get": "list_proxy"})),
    # NEW api for get name of shop
    re_path(r"^shop/name$", ShopSet.as_view({"get": "get_shop_name"})),
    # Return today information from cash from current shop
    re_path(r"^saletoday$", CashInfoViewSet.as_view({"get": "sale_today"})),
    # Return today amount of checks and sumTO from current shop
    re_path(
        r"^singlesummarytoday", CashInfoViewSet.as_view({"get": "cash_summary_today"})
    ),
    # url(r'^get_buyer_info/(?P<waresode>[\w]+)$', SetDBSet.as_view({'get': 'get_buyer_info'})),
    # Block for mobile Check app
    re_path(r"^check/create$", CheckViewSet.as_view({"post": "create_check"})),
    re_path(r"^check/complete$", CheckViewSet.as_view({"post": "complete"})),
    re_path(r"^check/get-check-info$", CheckViewSet.as_view({"get": "get_check_info"})),
    re_path(r"^check/change$", CheckViewSet.as_view({"post": "change_check"})),
    re_path(r"^check/remove$", CheckViewSet.as_view({"post": "remove_wares"})),
    re_path(r"^check/list", CheckViewSet.as_view({"get": "get_check_list"})),
    re_path(
        r"^check/send-wares$", CheckViewSet.as_view({"post": "send_wares_to_check"})
    ),
    # send photo
    re_path(r"^uploadphoto", CheckViewSet.as_view({"post": "upload_photo"})),
    # Return data about private trading mark
    re_path(
        r"^gettrademarkdata", PrivateTradeMark.as_view({"get": "get_trademark_data"})
    ),
    # Return list of private trademarks
    re_path(
        r"^gettrademarklist", PrivateTradeMark.as_view({"get": "get_trademark_list"})
    ),
    re_path(
        r"^current-data-cashier/(?P<warecode>[\w]+)$",
        CashInfoViewSet.as_view({"get": "current_data_cashier"}),
    ),
    re_path(
        r"^sleep-task/(?P<sleep_time>[\d]+)$",
        TestTask.as_view({"get": "run_sleep_task"}),
    ),
]
