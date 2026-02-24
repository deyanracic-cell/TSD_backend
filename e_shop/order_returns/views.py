from datetime import timedelta, datetime
from decimal import Decimal
from typing import Any

from constance import config
from django.db.models import QuerySet
from django.forms import ValidationError
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.generics import ListAPIView
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common.helpers import start_of_day
from common.utils.responses import custom_response, custom_response_client_error
from e_shop.models import Order, OrderCheque, OrderStatus, Ware, logger
from e_shop.order_returns.models import OrderReturn
from e_shop.order_returns.serializers import (
    OrderReturnCreateRequestSerializer,
    OrderReturnItemAddRequest,
    OrderReturnSerializer,
    OrderReturnStatusChangeRequestSerializer,
    ReturnableOrderSerializer,
    OrderReturnNonReturnableItemsSerializer,
)
from e_shop.order_returns.services.order_return_cheque_service import (
    create_soft_return_cheque,
)
from e_shop.order_returns.services.order_return_service import OrderReturnService
from e_shop.serializers import OrderCompactSerializer
from hms_auth.models import HMSUser


class ReturnableOrdersListViewPaginator(LimitOffsetPagination):
    default_limit = 10


@extend_schema_view(
    get=extend_schema(
        description="Список заказов для которых можно выполнить возврат.",
        tags=["OrderReturns"],
        parameters=[
            OpenApiParameter(
                name="limit",
                type=int,
                description="Количество элементов на странице (по умолчанию 10).",
            ),
            OpenApiParameter(
                name="offset",
                type=int,
                description="Индекс элемента с которого начинается страница.",
            ),
        ],
    ),
)
class ReturnableOrdersListView(ListAPIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    queryset = Order.objects  # type: ignore[assignment]
    serializer_class = ReturnableOrderSerializer
    pagination_class = ReturnableOrdersListViewPaginator

    @extend_schema(
        description="Список заказов для которых можно выполнить возврат.",
        tags=["OrderReturns"],
        parameters=[
            OpenApiParameter(
                name="limit",
                type=int,
                description="Количество элементов на странице (по умолчанию 10).",
            ),
            OpenApiParameter(
                name="offset",
                type=int,
                description="Индекс элемента с которого начинается страница.",
            ),
        ],
        responses={
            200: OpenApiResponse(
                description="Список заказов",
                response=ReturnableOrderSerializer(many=True),
            ),
        },
    )
    def get_queryset(self) -> QuerySet:
        allowed_statuses = (OrderStatus.DONE,)

        start_date = datetime.now() - timedelta(
            days=int(config.ESHOP_ORDER_RETURN_DAYS_LIMIT)
        )
        start_date = start_of_day(start_date)

        return Order.objects.filter(
            status__in=allowed_statuses, time_slot__start__gte=start_date
        )


@extend_schema_view(
    get=extend_schema(
        description="Поиск заказов по номеру или по чеку.",
        tags=["OrderReturns"],
        parameters=[
            OpenApiParameter(
                name="order_number",
                type=str,
                description="Номер заказа по котором выполняется поиск.",
            ),
            OpenApiParameter(
                name="cheque_number",
                type=str,
                description="Номер чека для поиска заказа.",
            ),
        ],
    ),
)
class OrderSearchByNumberAPIView(APIView):
    def get(self, request: Request) -> Response:
        order_number = request.query_params.get("order_number")
        cheque_number = request.query_params.get("cheque_number")

        # Ограничение поиска по статусу завершенного заказа и по кол-ву дней когда можно сделать возврат.
        allowed_statuses = (OrderStatus.DONE,)
        start_date = datetime.now() - timedelta(
            days=int(config.ESHOP_ORDER_RETURN_DAYS_LIMIT)
        )
        start_date = start_of_day(start_date)

        if order_number:
            orders = Order.objects.filter(
                status__in=allowed_statuses, time_slot__start__gte=start_date
            )
            orders = orders.filter(number=order_number)
        elif cheque_number:
            cheques = OrderCheque.objects.filter(
                date__gte=start_date, cheque_id=cheque_number
            )
            orders = [cheque.order for cheque in cheques]
            orders = [order for order in orders if order.status in allowed_statuses]
        else:
            raise ValidationError(
                "Необходимо указать номер заказа (order_number) или номер чека (cheque_number)."
            )

        serialized_orders = OrderCompactSerializer(
            orders, many=True
        )  # Предполагается, что у вас есть сериализатор для модели Order
        return custom_response(serialized_orders.data)


class OrderReturnAPIView(APIView):
    """
    API view для создания и получения данных возврата заказа.
    """

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Получить данные возврата заказа.",
        tags=["OrderReturns"],
        responses={200: OrderReturnSerializer(many=False)},
    )
    def get(self, request: Request, pk: str) -> Response:
        try:
            order_return = OrderReturn.objects.get(pk=pk)
            serializer = OrderReturnSerializer(order_return)
        except OrderReturn.DoesNotExist:
            return custom_response_client_error(
                {}, 404, message=f"Заказ с id={pk} отсутствует в базе."
            )

        return custom_response(serializer.data)

    @extend_schema(
        description="Создать возврат заказа.",
        tags=["OrderReturns"],
        responses={201: OrderReturnSerializer()},
        request=OrderReturnCreateRequestSerializer(),
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = OrderReturnCreateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order: Order = serializer.validated_data["order"]
        user: HMSUser = serializer.validated_data["user"]

        order_return = OrderReturnService.create(order, user)

        serializer = OrderReturnSerializer(order_return)
        return custom_response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        description="Отменить возврат заказа.",
        tags=["OrderReturns"],
        responses={200: OrderReturnSerializer()},
    )
    def delete(self, request: Request, pk: str) -> Response:
        try:
            order_return: OrderReturn = OrderReturn.objects.get(pk=pk)
            OrderReturnService.cancel(order_return)

            order_return.reload()
            serializer = OrderReturnSerializer(order_return)
        except OrderReturn.DoesNotExist:
            return custom_response_client_error(
                {}, 404, message=f"Заказ с id={pk} отсутствует в базе."
            )

        return custom_response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        description="Изменить статус возврата заказа.",
        tags=["OrderReturns"],
        parameters=[],
        request=OrderReturnStatusChangeRequestSerializer(),
        responses={200: OrderReturnSerializer()},
    )
    def patch(self, request: Request, pk: str) -> Response:
        try:
            order_return: OrderReturn = OrderReturn.objects.get(pk=pk)
            serializer = OrderReturnStatusChangeRequestSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            status = serializer.validated_data["status"]

            OrderReturnService.change_status(order_return, status)
            order_return.reload()
            create_soft_return_cheque(order_return)

        except OrderReturn.DoesNotExist:
            return custom_response_client_error(
                {}, 404, message=f"Заказ с id={pk} отсутствует в базе."
            )

        serializer = OrderReturnSerializer(order_return)

        return custom_response(serializer.data)


@extend_schema_view(
    post=extend_schema(
        description="Добавить товар возврата.",
        tags=["OrderReturns"],
        parameters=[],
        request=OrderReturnItemAddRequest(),
        responses={200: OrderReturnSerializer()},
    ),
)
class OrderReturnItemsAPIView(APIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Добавить товар возврата.",
        tags=["OrderReturns"],
        request=OrderReturnItemAddRequest(),
        responses={200: OrderReturnSerializer()},
    )
    def post(self, request: Request, pk: str) -> Response:
        order_return: OrderReturn = OrderReturn.objects.get(pk=pk)

        serializer = OrderReturnItemAddRequest(data=request.data)
        serializer.is_valid(raise_exception=True)

        # user: HMSUser = serializer.validated_data["user"]
        ware: Ware = serializer.validated_data["ware"]
        quantity: Decimal = serializer.validated_data["quantity"]

        OrderReturnService.add_or_update_item(order_return, ware, quantity)
        order_return.reload()

        return custom_response(
            OrderReturnSerializer(instance=order_return).data, status=200
        )


@extend_schema_view(
    post=extend_schema(
        description="Получить список невозвратных товаров.",
        tags=["OrderReturns"],
        parameters=[],
        responses={200: OrderReturnNonReturnableItemsSerializer()},
    ),
)
class NoneReturnableItemsAPIView(APIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Получить список невозвратных товаров.",
        tags=["OrderReturns"],
        responses={200: OrderReturnNonReturnableItemsSerializer()},
    )
    def get(self, request: Request) -> Response:
        non_returnable_items = []

        if not config.ESHOP_DELIVERY_BARCODE:
            logger.warning("Не настроена константа ESHOP_DELIVERY_BARCODE")
        else:
            non_returnable_items.append(config.ESHOP_DELIVERY_BARCODE)

        if not config.ESHOP_PACKING_BARCODE:
            logger.warning("Не настроена константа ESHOP_PACKING_BARCODE")
        else:
            non_returnable_items.append(config.ESHOP_PACKING_BARCODE)

        serializer = OrderReturnNonReturnableItemsSerializer(
            data={"codes": non_returnable_items}
        )
        serializer.is_valid(raise_exception=True)

        return custom_response(serializer.data, status=status.HTTP_200_OK)
