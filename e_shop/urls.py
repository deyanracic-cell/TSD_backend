from django.urls import include, path, re_path, register_converter

from common.converters import DateConverter
from e_shop.views import (
    EShopAdminView,
    EShopKomtetView,
    EShopManagementView,
    EShopOrderView,
    EShopZoneView,
    OldEShopPickingView,
    OrderListView,
    PickingView,
    EShopSegmentView,
)

register_converter(DateConverter, "date")

urlpatterns = [
    path(r"orders/", OrderListView.as_view(), name="order-list"),
    path(
        r"orders/<str:pk>/issue",
        EShopOrderView.as_view({"post": "post_issue"}),
        name="order-issue",
    ),
    # зафиксировать "исполнение" заказа
    path(
        r"orders/<str:pk>/cancel", EShopOrderView.as_view({"post": "post_cancel"})
    ),  # отмена заказа
    path(
        r"orders/<str:pk>/unpack",
        EShopOrderView.as_view({"post": "post_unpack"}),
        name="order-unpack",
    ),
    # расформировать заказа
    path(
        r"orders/<str:pk>/status",
        EShopOrderView.as_view({"get": "get_curent_order_status"}),
        name="order-status",
    ),
    re_path(
        r"^orders/(?P<order_pk>[\w-]+)/cheque$",
        EShopOrderView.as_view(
            {"post": "post_order_cheque", "get": "get_order_cheque"}
        ),
    ),
    # Отборка заказов.
    path(r"pickings", PickingView.as_view({"post": "post"})),
    path(r"pickings/active", PickingView.as_view({"get": "get_active_by_user"})),
    path(r"pickings/<str:pk>", PickingView.as_view({"get": "get"})),
    path(r"pickings/<str:pk>/route", PickingView.as_view({"get": "get_route"})),
    path(
        r"pickings/<str:pk>/zones",
        PickingView.as_view({"get": "get_zones", "post": "post_zones"}),
    ),
    path(
        r"pickings/<str:pk>/completed-orders",
        PickingView.as_view({"get": "get_completed_orders"}),
    ),
    path(r"pickings/<str:pk>/close", PickingView.as_view({"put": "put_close"})),
    path(r"pickings/<str:pk>/wares", PickingView.as_view({"post": "post_wares"})),
    path(
        r"pickings/<str:pk>/wares/replace",
        PickingView.as_view({"post": "post_wares_replace"}),
    ),
    path(
        r"pickings/<str:pk>/wares/reset",
        PickingView.as_view({"post": "reset_wares_replace"}),
    ),
    # Получить доступные заказы
    re_path(
        r"^get-available-orders", PickingView.as_view({"get": "get_available_orders"})
    ),
    # GET: Получить неотобранные товары по заданию
    re_path(r"^get-wares", OldEShopPickingView.as_view({"get": "get_wares"})),
    # GET: Зоны заказов
    re_path(
        r"task-zones",
        OldEShopPickingView.as_view(
            {
                "get": "get_task_zones",
                "post": "post_task_zones",
                # 'delete': 'del_task_zones'
            }
        ),
    ),
    # GET: Получить все доступные статусы
    re_path(r"^all-statuses", OldEShopPickingView.as_view({"get": "get_all_statuses"})),
    # GET: Получить все доступные статусы
    # {
    #    ware_code: str|int
    # }
    # Получить чеки по отборке
    re_path(r"^get-cheques", OldEShopPickingView.as_view({"get": "get_cheques"})),
    # Получить чеки комтет
    path(
        r"reports/komtet/cheques/<date:dt>",
        EShopKomtetView.as_view({"get": "get_cheques"}),
    ),
    # Получить коробки по заказу
    re_path(r"^get-boxes", EShopAdminView.as_view({"get": "get_boxes"})),
    # Получить завершенные заказы
    re_path(
        r"^get-complete-orders", EShopAdminView.as_view({"get": "get_complete_orders"})
    ),
    # Получить подготовленные заказы
    re_path(
        r"^get-prepared-orders", EShopAdminView.as_view({"get": "get_prepared_orders"})
    ),
    # Выдать заказы
    re_path(r"^issue-orders", EShopAdminView.as_view({"post": "issue_orders"})),
    # Чеки заказов
    re_path(r"^cheque-orders", EShopAdminView.as_view({"post": "cheque_orders"})),
    # Комплектация заказа
    re_path(r"^prepare-order", EShopAdminView.as_view({"post": "prepare_order"})),
    # Управление зонами
    re_path(r"^zone-priority", EShopZoneView.as_view({"post": "post_zones_priority"})),
    re_path(
        r"^zone",
        EShopZoneView.as_view(
            {"get": "get_zones", "post": "post_zone", "delete": "delete_zone"}
        ),
    ),
    re_path(r"^segment", EShopSegmentView.as_view({"get": "get_segments"})),
    # Управление отборками
    re_path(
        r"^management-get-orders", EShopManagementView.as_view({"get": "get_orders"})
    ),
    re_path(
        r"^management-delete-picking",
        EShopManagementView.as_view({"post": "delete_picking"}),
    ),
    # Возвраты
    re_path(
        r"^order-returns/",
        include(("e_shop.order_returns.urls", "e_shop"), namespace="order_returns"),
    ),
    # Списания
    re_path(
        r"^order-write-offs/",
        include(
            ("e_shop.order_writeoffs.urls", "e_shop"), namespace="order_write_offs"
        ),
    ),
    # Редактирование заказа
    re_path(
        r"^order-editing/",
        include(("e_shop.order_editing.urls", "e_shop"), namespace="order_editing"),
    ),
]
