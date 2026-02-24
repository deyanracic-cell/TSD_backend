from datetime import datetime, timedelta
from typing import Dict, Any

from django.db.models import QuerySet
from drf_spectacular.utils import (
    extend_schema_view,
    extend_schema,
    OpenApiParameter,
    OpenApiResponse,
)
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet

import e_shop.order_editing.services.order_editing_service as order_editing_service
from common.helpers import start_of_day
from common.utils.responses import custom_response, custom_response_client_error
from e_shop.models import Order, OrderStatus, OrderSourceTypes
from e_shop.order_editing.models import OrderEditing
from e_shop.order_editing.serializers import (
    OrdersForEditingSerializer,
    OrderEditingSerializer,
    OrderEditingRequestSerializer,
    OrderSerializer,
    EditingWareSerializer,
)
from e_shop.services.ware_service import get_services


class OrdersForEditingViewPaginator(LimitOffsetPagination):
    default_limit = 10


@extend_schema_view(
    get=extend_schema(
        description="Список заказов доступных для редактирования.",
        tags=["OrderEditing"],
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
    )
)
class OrdersForEditingListView(ListAPIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    # queryset = Order.objects
    serializer_class = OrdersForEditingSerializer
    pagination_class = OrdersForEditingViewPaginator

    @extend_schema(
        description="Список заказов доступных для редактирования.",
        tags=["OrderEditing"],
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
                response=OrdersForEditingSerializer(many=True),
            ),
        },
    )
    def get_queryset(self) -> QuerySet:
        allowed_statuses = OrderStatus.ISSUE_WAIT

        start_date = datetime.now() - timedelta(days=30)
        start_date = start_of_day(start_date)

        return Order.objects.filter(
            status__in=allowed_statuses,
            time_slot__start__gte=start_date,
            source_type=OrderSourceTypes.SHOP,
        )


class OrderEditingView(ViewSet):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Данные активного редактирования заказа.",
        parameters=[
            OpenApiParameter(
                name="user_id", type=int, description="ID пользователя", required=True
            ),
        ],
        responses={
            200: OpenApiResponse(
                description="Активный заказ пользователя.",
                response=OrdersForEditingSerializer(many=False),
            ),
        },
    )
    @action(detail=True, methods=["GET"])
    def get_active_by_user(self, request: Request) -> Response:
        user_id_raw = request.GET.get("user_id")
        if user_id_raw is None:
            return custom_response_client_error(
                data={},
                status=status.HTTP_400_BAD_REQUEST,
                message="Необходимо передать user_id.",
            )
        try:
            user_id = int(user_id_raw)
        except (TypeError, ValueError):
            return custom_response_client_error(
                data={},
                status=status.HTTP_400_BAD_REQUEST,
                message="Некорректный user_id.",
            )

        editing = OrderEditing.objects.get_editing_by_user(user_id)
        if not editing:
            return custom_response_client_error(
                data={},
                status=status.HTTP_404_NOT_FOUND,
                message="Отсутствует активное редактирование заказа.",
            )
        else:
            return custom_response(OrderEditingSerializer(editing).data)

    @extend_schema(
        description="Создание редактирования заказа.",
    )
    @action(detail=True, methods=["POST"])
    def post(self, request: Request) -> Response:
        serializer = OrderEditingRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        editing = order_editing_service.get_or_create_order_editing(
            **serializer.validated_data
        )
        editing.start()
        return custom_response(OrderEditingSerializer(editing).data)

    @extend_schema(description="Получение товаров заказа")
    @action(detail=True, methods=["GET"])
    def get_by_pk(self, request: Request, pk: str) -> Response:
        editing = OrderEditing.objects.get_object_or_404(pk)

        return custom_response(OrderSerializer(editing.order).data)

    @extend_schema(description="Изменение данных о товаре в заказе")
    @action(detail=True, methods=["POST"])
    def change_item(self, request: Request, pk: str) -> Response:
        editing = OrderEditing.objects.get_object_or_404(pk)

        serializer = EditingWareSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        editing_ware = serializer.validated_data

        order_editing_service.change_ware(editing.order, editing_ware)

        return custom_response(OrderSerializer(editing.order).data)

    @action(detail=True, methods=["PATCH"])
    def confirm_editing(self, request: Request, pk: str) -> Response:
        editing = OrderEditing.objects.get_object_or_404(pk)
        order_editing_service.confirm_order_editing(editing)
        return custom_response({})

    @action(detail=True, methods=["DELETE"])
    def cancel_editing(self, request: Request, pk: str) -> Response:
        editing = OrderEditing.objects.get_object_or_404(pk)
        order_editing_service.cancel_order_editing(editing)
        return custom_response({})


@extend_schema_view(
    post=extend_schema(
        description="Получить список не редактируемых товаров.",
        tags=["OrderEditing"],
        parameters=[],
    ),
)
class NonEditableItemsView(APIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        description="Получить список не редактируемых товаров.",
        tags=["OrderEditing"],
    )
    def get(self, request: Request) -> Response:
        data: Dict[str, Any] = {}
        non_returnable_items = get_services()

        data.setdefault("codes", non_returnable_items)

        return custom_response(data, status=status.HTTP_200_OK)
