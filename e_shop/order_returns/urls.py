from django.urls import path

from e_shop.order_returns.views import (
    OrderReturnAPIView,
    OrderReturnItemsAPIView,
    OrderSearchByNumberAPIView,
    ReturnableOrdersListView,
    NoneReturnableItemsAPIView,
)

urlpatterns = [
    path(
        "returnable-orders/",
        ReturnableOrdersListView.as_view(),
        name="returnable_orders_list",
    ),
    path("search/", OrderSearchByNumberAPIView.as_view(), name="order_search"),
    path("<str:pk>/items/", OrderReturnItemsAPIView.as_view(), name="order_search"),
    path("<str:pk>/", OrderReturnAPIView.as_view(), name="order_return_detail"),
    path("", OrderReturnAPIView.as_view(), name="order_return"),
    path(
        "non-returnable-items",
        NoneReturnableItemsAPIView.as_view(),
        name="non_returnable_items",
    ),
]
