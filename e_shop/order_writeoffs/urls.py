from django.urls import path

from e_shop.order_writeoffs.views import (
    OrderWriteOffAPIView,
    ReturnedOrderListView,
    OrderWriteOffItemsAPIView,
    OrderSearchByNumberAPIView,
)

urlpatterns = [
    path("returned-orders/", ReturnedOrderListView.as_view(), name="returned-orders"),
    path("search/", OrderSearchByNumberAPIView.as_view(), name="order_search"),
    path(
        "<str:pk>/items/",
        OrderWriteOffItemsAPIView.as_view(),
        name="write_off_items_update",
    ),
    path("<str:pk>/", OrderWriteOffAPIView.as_view(), name="write_off_detail"),
    path("", OrderWriteOffAPIView.as_view(), name="order_return"),
]
