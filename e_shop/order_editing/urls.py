from django.urls import path

from e_shop.order_editing.views import (
    OrdersForEditingListView,
    NonEditableItemsView,
    OrderEditingView,
)

urlpatterns = [
    path(
        "available-orders/",
        OrdersForEditingListView.as_view(),
        name="orders_for_editing_list",
    ),
    path("active/", OrderEditingView.as_view({"get": "get_active_by_user"})),
    path(
        "non-editable-items/",
        NonEditableItemsView.as_view(),
        name="non_editable_items_list",
    ),
    path("", OrderEditingView.as_view({"post": "post"}), name="order_editing"),
    path(
        "<str:pk>/",
        OrderEditingView.as_view(
            {"get": "get_by_pk", "patch": "confirm_editing", "delete": "cancel_editing"}
        ),
        name="order_editing",
    ),
    path(
        "<str:pk>/item/",
        OrderEditingView.as_view({"post": "change_item"}),
        name="order_editing",
    ),
]
