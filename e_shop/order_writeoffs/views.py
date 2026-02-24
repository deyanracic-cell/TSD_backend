import datetime
from typing import Any

from django.forms import ValidationError
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from mongoengine import DoesNotExist
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.generics import ListAPIView
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common.utils.responses import custom_response, custom_response_client_error
from e_shop.models import OrderCheque, Ware
from e_shop.order_returns.models import OrderReturn, OrderReturnQuerySet
from e_shop.order_returns.serializers import OrderReturnSerializer
from e_shop.order_writeoffs.models import OrderWriteOff
from e_shop.order_writeoffs.serializers import (
    OrderWriteOffSerializer,
    OrderWriteOffCreateRequestSerializer,
    OrderWriteOffChangeRequestSerializer,
    OrderWriteOffItemAddRequest,
    OrderWriteOffStatusChangeRequestSerializer,
)
from e_shop.order_writeoffs.serializers import ReturnedOrderSerializer
from e_shop.order_writeoffs.services import OrderWriteOffService
from e_shop.serializers import OrderCompactSerializer
from hms_auth.models import HMSUser


class ReturnedOrdersListViewPaginator(LimitOffsetPagination):
    default_limit = 10


@extend_schema_view(
    get=extend_schema(
        description="Список заказов для которых можно выполнить списание.",
        tags=["OrderWriteOffs"],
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
class ReturnedOrderListView(ListAPIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    queryset: OrderReturnQuerySet = OrderReturn.objects  # type: ignore[assignment]
    serializer_class = ReturnedOrderSerializer
    pagination_class = ReturnedOrdersListViewPaginator

    @extend_schema(
        description="Список заказов для которых можно выполнить списание.",
        tags=["OrderWriteOffs"],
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
                response=ReturnedOrderSerializer(many=True),
            ),
        },
    )
    def get_queryset(self) -> Any:
        return self.queryset.get_finished()


@extend_schema_view(
    get=extend_schema(
        description="Поиск заказов по номеру или по чеку.",
        tags=["OrderWriteOffs"],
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

        # Ограничение поиска по статусу завершенного заказа и по кол-ву дней когда можно сделать списание.
        orders_return = OrderReturn.objects.get_finished()
        orders = orders_return.get_orders()

        if order_number:
            orders = orders.filter(number=order_number)
        elif cheque_number:
            cheques = OrderCheque.objects.filter(
                order__in=orders, cheque_id=cheque_number
            )
            orders = [cheque.order for cheque in cheques]
        else:
            raise ValidationError(
                "Необходимо указать номер заказа (order_number) или номер чека (cheque_number)."
            )

        serialized_orders = OrderCompactSerializer(orders, many=True)
        return custom_response(serialized_orders.data)


class OrderWriteOffAPIView(APIView):
    """
    API view для создания и получения данных акта списания.
    """

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Получить данные акта списания.",
        tags=["OrderWriteOffs"],
        responses={200: OrderWriteOffSerializer(many=False)},
    )
    def get(self, request: Request, pk: str) -> Response:
        try:
            order_write_off = OrderWriteOff.objects.get(pk=pk)
        except DoesNotExist:
            return custom_response_client_error(
                {}, 404, message=f"Заказ с id={pk} отсутствует в базе."
            )
        serializer = OrderWriteOffSerializer(order_write_off)

        return custom_response(serializer.data)

    @extend_schema(
        description="Создать акт списания.",
        tags=["OrderWriteOffs"],
        responses={201: OrderReturnSerializer()},
        request=OrderWriteOffCreateRequestSerializer(),
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = OrderWriteOffCreateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order_return: OrderReturn = serializer.validated_data["order_return"]
        user: HMSUser = serializer.validated_data["user"]

        order_write_off = OrderWriteOffService.create(order_return, user)

        serializer = OrderWriteOffSerializer(order_write_off)
        return custom_response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        description="Отменить акт списания.",
        tags=["OrderReturns"],
        responses={200: OrderReturnSerializer()},
    )
    def delete(self, request: Request, pk: str) -> Response:
        try:
            order_write_off: OrderWriteOff = OrderWriteOff.objects.get(pk=pk)
        except DoesNotExist:
            return custom_response_client_error(
                {}, 404, message=f"Заказ с id={pk} отсутствует в базе."
            )
        OrderWriteOffService.cancel(order_write_off)

        order_write_off.reload()
        serializer = OrderReturnSerializer(order_write_off)
        return custom_response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        description="Изменить статус акт списания.",
        tags=["OrderWriteOffs"],
        parameters=[],
        request=OrderWriteOffStatusChangeRequestSerializer(),
        responses={200: OrderReturnSerializer()},
    )
    def patch(self, request: Request, pk: str) -> Response:
        try:
            order_write_off: OrderWriteOff = OrderWriteOff.objects.get(pk=pk)
        except DoesNotExist:
            return custom_response_client_error(
                {}, 404, message=f"Заказ с id={pk} отсутствует в базе."
            )
        serializer = OrderWriteOffChangeRequestSerializer(
            data=request.data, instance=order_write_off
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        serializer = OrderWriteOffSerializer(instance)

        return custom_response(serializer.data)


@extend_schema_view(
    post=extend_schema(
        description="Добавить товар в акт списания.",
        tags=["OrderWriteOffs"],
        parameters=[],
        request=OrderWriteOffItemAddRequest(),
        responses={200: OrderReturnSerializer()},
    ),
)
class OrderWriteOffItemsAPIView(APIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Добавить акт списания.",
        tags=["OrderWriteOffs"],
        request=OrderWriteOffItemAddRequest(),
        responses={200: OrderWriteOffSerializer()},
    )
    def post(self, request: Request, pk: str) -> Response:
        order_write_off: OrderWriteOff = OrderWriteOff.objects.get(pk=pk)

        serializer = OrderWriteOffItemAddRequest(data=request.data)
        serializer.is_valid(raise_exception=True)

        ware: Ware = serializer.validated_data["ware"]
        date_manufacture: datetime.date = serializer.validated_data["date_manufacture"]

        order_write_off.update_item(ware, date_manufacture)
        order_write_off.save()

        return custom_response(
            OrderWriteOffSerializer(instance=order_write_off).data, status=200
        )
