import datetime
import functools
import logging
from rest_framework import status

from operator import itemgetter
from typing import Dict, List, Any, Optional

import mongoengine

from constance import config
from django.core.exceptions import ImproperlyConfigured
from django.db.utils import OperationalError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)
from mongoengine.queryset.visitor import Q
from rest_framework import generics, pagination, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from common.cashbox.helpers import start_of_day
from common.decorators import handle_error, handle_error_new
from common.user_activity.models import HMSUserActivity, ActivityType
from common.utils.responses import custom_response, custom_response_client_error
from e_shop.exceptions import ErrorMessages, EShopException
from e_shop.form_serializers import (
    OrderIssueRequestSerializer,
    PickingCreateSerializer,
    PickingWareAddSerializer,
    PickingWareReplaceSerializer,
    PickingWareResetSerailzer,
    PrepareOrderRequestSerializer,
    ZonesPriorityRequestSerializer,
)
from e_shop.models import (
    Box,
    Order,
    OrderBox,
    OrderSourceTypes,
    OrderStatus,
    OrderWare,
    Picking,
    Zone,
    Segment,
    ORDER_SOURCE_MARKETPLACE,
)
from e_shop.serializers import (
    BoxSerializer,
    FullOrderSerializer,
    ManagementOrderSerializer,
    OldOrderSerializer,
    OrderChequeSerializer,
    OrderCompactSerializer,
    PickingResponseSerializer,
    PickingSerializer,
    PickingZoneAddSerializer,
    ResponseAvailableOrderSerializer,
    ResponseCompletedOrdersSerializer,
    ResponseErrorSerializer,
    ResponsePickingZonesSerializer,
    ResponseSerializer,
    ZoneSerializer,
    SegmentSerializer,
)
from e_shop.services import (
    order_selection,
    picking_route_service,
    picking_service,
)
from e_shop.services.cashbox.service import CashboxService, get_komtet_cheques_by_date
from e_shop.services.loyality.dto import (
    DeliveringOrderStartCommand,
    PickingOrderStartCommand,
)
from e_shop.services.loyality.serializers import BaseOrderCommandSerializer
from e_shop.tasks import (
    send_loyality_order_command,
    send_marketplace_order_command,
)
from hms_auth.models import HMSUser
from nevada.settings import SOFT_CHEQUES_PREFIX
from e_shop.utils import sort_orders_by_time_and_quantity

logger = logging.getLogger(__name__)


def get_task(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        user_id = (
            request.COOKIES.get("userid")
            or request.data.get("user_id")
            or request.GET.get("user_id")
        )
        try:
            assert user_id, "Отсутствует user_id"
            task = Picking.objects.get_task(int(user_id))
            return method(self, request, task)
        except AssertionError as e:
            code = getattr(e, "code", 1)
            message = getattr(e, "message", "") or ".".join(getattr(e, "args", []))
            return Response(dict(error=True, code=code, message=message))
        except (ImproperlyConfigured, OperationalError):
            message = ErrorMessages.enum_message(ErrorMessages.SOFT_CHEQUES_ERROR)
            return Response(
                {
                    "error": True,
                    "code": ErrorMessages.SOFT_CHEQUES_ERROR,
                    "message": message,
                }
            )

    return wrapper


class EShopZoneView(viewsets.ViewSet):
    """Отборка интернет магазина"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    @action(detail=True)
    @handle_error()
    def get_zones(self, request):
        zones = Zone.objects.order_by("priority")
        return [ZoneSerializer(z).data for z in zones]

    @action(detail=True)
    @handle_error()
    def post_zones_priority(self, request):
        req = ZonesPriorityRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        zones = []
        for data in req.validated_data.get("zones"):
            try:
                zone = Zone.objects.get(pk=data["id"])
                zone.modify(priority=data["priority"])
                zones.append(zone)
            except (
                mongoengine.errors.DoesNotExist,
                mongoengine.errors.MultipleObjectsReturned,
                AttributeError,
            ):
                pass
        return [ZoneSerializer(z).data for z in zones]

    @action(detail=True)
    @handle_error()
    def post_zone(self, request):
        req = ZoneSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        zone_id = request.data.get("id")

        if zone_id:
            try:
                zone = Zone.objects.get(pk=zone_id)
            except (
                mongoengine.errors.DoesNotExist,
                mongoengine.errors.MultipleObjectsReturned,
            ):
                raise EShopException(code=ErrorMessages.ERROR_ZONE_NOT_FOUND)
            try:
                zone.update(**req.validated_data)
            except mongoengine.errors.OperationError:
                raise EShopException(code=ErrorMessages.ERROR_ZONE_UPDATE)
        else:
            zone = Zone.objects.create(**req.validated_data)
        zone.save()
        zone.reload()
        return ZoneSerializer(zone).data

    @action(detail=True)
    @handle_error()
    def delete_zone(self, request):
        count = 0
        if request.data.get("id"):
            try:
                count = Zone.objects.get(pk=request.data.get("id")).delete()
            except (
                mongoengine.errors.MultipleObjectsReturned,
                mongoengine.errors.DoesNotExist,
            ):
                pass
        return {"deleted": count}


class EShopSegmentView(viewsets.ViewSet):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @action(detail=True)
    @handle_error()
    def get_segments(self, request):
        segments = Segment.objects
        return [SegmentSerializer(s).data for s in segments]


class PickingView(viewsets.ViewSet):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(
        tags=["Pickings"],
        description="Данные отборки с указанным id.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: PickingResponseSerializer()},
    )
    def get(self, request, pk):
        picking = Picking.objects.get_object_or_404(pk=pk)
        return custom_response(PickingSerializer(picking).data)

    @extend_schema(
        tags=["Pickings"],
        description="Создает отборку по указанным заказам.",
        parameters=[],
        request=PickingCreateSerializer,
        responses={200: PickingResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def post(self, request: Request) -> Response:
        serializer = PickingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user: HMSUser = serializer.validated_data["user"]
        orders_data: List[dict] = serializer.validated_data["orders"]

        picking = picking_service.get_active_picking_by_user_id(user.UserId)
        if picking and len(picking.orders) > 0:
            raise EShopException(
                f"У пользователя (user_id={user.UserId}) уже есть активная отборка: {picking}"
            )

        if not picking:
            picking = Picking.objects.create(user_id=user.UserId)

        # FIXME: требует рефакторинга.
        # Проверка возможности создания отборки.
        for order_data in orders_data:
            order: Order
            box: Box
            order, box = order_data["order"], order_data["box"]

            if order.complete or not order.is_available_for_picking():
                raise EShopException(
                    f"Нельзя создать отборку с заказом #{order.number}, заказ уже отобран или отбирается."
                )

            zones_info = order.get_zones_info()
            if len(list(filter(lambda zone: not zone["status"], zones_info))) == 0:
                raise EShopException(f"Нет доступных зон для заказа #{order.number}")

            picking_service.check_parallel_picking_for_order(order)

        for order_data in orders_data:
            order, box = order_data["order"], order_data["box"]

            picking.update(push__orders=order)
            picking.reload()

            order.update(push__boxes=OrderBox(box=box, picking=picking))
            order.update(set__status=OrderStatus.PICKING)
            order.reload()
            if order.source_type == OrderSourceTypes.SHOP:
                command = PickingOrderStartCommand(
                    key=str(order.order_id),
                    order_id=str(order.order_id),
                    created_by=f"HMS.{__name__}",
                    source_type=order.source_type.value,
                )
                send_loyality_order_command.delay(
                    BaseOrderCommandSerializer(instance=command).data
                )
            elif order.source_type in ORDER_SOURCE_MARKETPLACE:
                command = PickingOrderStartCommand(
                    key=str(order.order_id),
                    order_id=str(order.order_id),
                    created_by=(f"HMS.{__name__}"),
                    source_type=order.source_type.value,
                )
                logger.info(
                    f"Data: {BaseOrderCommandSerializer(instance=command).data}"
                )
                send_marketplace_order_command.delay(
                    BaseOrderCommandSerializer(instance=command).data
                )

            HMSUserActivity.start_activity(
                user.UserId, ActivityType.PICKING, str(picking.pk)
            )

        return custom_response(PickingSerializer(picking).data)

    @extend_schema(
        tags=["Pickings"],
        description="Данные активной отборки пользователя.",
        parameters=[
            OpenApiParameter(
                name="user_id",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description="ID пользователя",
            ),
        ],
        responses={
            200: PickingResponseSerializer(),
            404: ResponseErrorSerializer(),
        },
    )
    @action(detail=True, methods=["get"])
    def get_active_by_user(self, request) -> Response:
        user_id = request.GET.get("user_id")
        if not user_id:
            return custom_response_client_error(
                {}, message="Укажите id пользователя, для получения активной отборки."
            )

        picking = picking_service.get_active_picking_by_user_id(user_id)
        if not picking or not picking.orders:
            return custom_response_client_error(
                PickingSerializer(picking).data,
                status=404,
                message=f"Активная отборка у пользователя (user_id={user_id}) отсутствует.",
            )

        return custom_response(PickingSerializer(picking).data)

    @extend_schema(
        tags=["Pickings"],
        description="Маршрут отборки с указанным id.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
    )
    @action(detail=True, methods=["get"])
    def get_route(self, request, pk):
        picking = Picking.objects.get_object_or_404(pk=pk)

        route = picking_route_service.get_route_orders(picking)

        return custom_response(route, message=f"Запрос маршрута по отборке id={pk}")

    @extend_schema(
        tags=["Pickings"],
        description="Возвращает зоны отборки.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: ResponsePickingZonesSerializer()},
    )
    @action(detail=True, methods=["get"])
    def get_zones(self, request, pk):
        """Возвращает зоны отборки."""
        picking = Picking.objects.get_object_or_404(pk=pk)

        return custom_response({"zones": self._get_picking_available_zones(picking)})

    @extend_schema(
        tags=["Pickings"],
        description="Устанавливает зоны отборки.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        request=PickingZoneAddSerializer(),
        responses={200: ResponsePickingZonesSerializer()},
    )
    def post_zones(self, request, pk):
        """Установка зон отборки."""
        picking = Picking.objects.get_object_or_404(pk=pk)

        serializer = PickingZoneAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        zones = serializer.validated_data.get("zones", [])
        picking.zones = zones
        picking.save()

        return custom_response({"zones": self._get_picking_available_zones(picking)})

    def _get_picking_available_zones(self, picking: Picking):
        picking_zones = []
        available_zones = picking.get_available_zones(False)
        for zone_data in available_zones:
            picking_zones.append(
                {
                    "taken": zone_data["taken"],
                    **ZoneSerializer(zone_data["zone"]).data,
                }
            )
        return picking_zones

    @extend_schema(
        tags=["Pickings"],
        description="Список заказов, отборка которых завершится при закрытии отборки.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: ResponseCompletedOrdersSerializer()},
    )
    @action(detail=True, methods=["get"])
    def get_completed_orders(self, request, pk):
        picking = Picking.objects.get_object_or_404(pk=pk)

        completed_orders = picking_service.get_completed_orders(picking)

        response_data = {
            "orders": completed_orders,
        }
        serializer = ResponseCompletedOrdersSerializer({"data": response_data})
        return Response(serializer.data)

    @extend_schema(
        tags=["Pickings"],
        description="Завершает отборку.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: ResponseSerializer()},
    )
    @action(detail=True, methods=["put"])
    def put_close(self, request: Request, pk: str) -> Response:
        picking: Picking = Picking.objects.get_object_or_404(pk=pk)
        selected_wares = []
        for order in picking.orders:
            selected_ware = [
                ware
                for ware in order.order_wares
                if ware.status != OrderWare.NOT_SELECTED
            ]
            selected_wares += selected_ware
            logger.info(
                f"Добавление услуг в результат отборки по заказу #{order.order_id}"
            )
            order_selection.add_picking_service_to_order(order)
            order_selection.add_delivery_service_to_order(order)
            order.save()

        if len(selected_wares) == 0:
            return Response(
                {"error": "Не отобрано ни одного товара. Завершение отборки запрещено"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not picking.is_marketplace() and not picking.is_new_eshop():
            CashboxService().create_picking_cheques(picking)

        picking_service.close_picking(picking)
        HMSUserActivity.end_activity(
            picking.user_id, ActivityType.PICKING, str(picking.pk)
        )
        return custom_response({})

    @extend_schema(
        tags=["Pickings"],
        description="Добавляет товар в отборку.",
        methods=["post"],
        request=PickingWareAddSerializer,
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: PickingResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def post_wares(self, request: Request, pk: str) -> Response:
        picking: Picking = Picking.objects.get_object_or_404(pk=pk)

        serializer = PickingWareAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data
        order, box_barcode = itemgetter("order", "box_barcode")(validated_data)
        ware_code, ware_barcode, quantity = itemgetter(
            "ware_code", "ware_barcode", "quantity"
        )(validated_data)

        if not validated_data.get("mark", ""):
            picking_service.add_picking_ware(
                picking, order, box_barcode, ware_code, ware_barcode, quantity
            )
        else:
            picking_service.add_picking_ware_with_mark(picking, order, validated_data)

        picking.reload()
        return custom_response(PickingSerializer(picking).data)

    @extend_schema(
        tags=["Pickings"],
        description="Добавляет замену товара в отборку.",
        methods=["post"],
        request=PickingWareReplaceSerializer,
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: PickingResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def post_wares_replace(self, request: Request, pk: str) -> Response:
        picking: Picking = Picking.objects.get_object_or_404(pk=pk)

        serializer = PickingWareReplaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data
        order, box_barcode = itemgetter("order", "box_barcode")(validated_data)
        ware_code, quantity = itemgetter("ware_code", "quantity")(validated_data)
        replace_ware_code, replace_ware_barcode = itemgetter(
            "replace_ware_code", "replace_ware_barcode"
        )(validated_data)
        mark = validated_data.get("mark", "")

        if not mark:
            picking_service.add_picking_ware_replace(
                picking,
                order,
                box_barcode,
                {"code": ware_code, "barcode": ""},
                {"code": replace_ware_code, "barcode": replace_ware_barcode},
                quantity,
            )
        else:
            picking_service.add_picking_ware_replace_with_mark(
                picking, order, validated_data
            )

        picking.reload()
        return custom_response(PickingSerializer(picking).data)

    @extend_schema(
        tags=["Pickings"],
        description="Очищает результат отборки товара в заказе.",
        methods=["post"],
        request=PickingWareResetSerailzer,
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="ID отборки",
            ),
        ],
        responses={200: PickingResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def reset_wares_replace(self, request, pk: str):
        picking: Picking = Picking.objects.get_object_or_404(pk=pk)

        serializer = PickingWareResetSerailzer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data
        order, ware = validated_data["order"], validated_data["ware"]

        picking_service.reset_picking_ware(picking, order, ware)

        picking.reload()
        return custom_response(PickingSerializer(picking).data)

    @extend_schema(
        tags=["Pickings"],
        description="Возвращает список заказов доступных для отборки.",
        methods=["get"],
        parameters=[],
        responses={200: ResponseAvailableOrderSerializer()},
    )
    @action(detail=True, methods=["get"])
    def get_available_orders(self, request: Request) -> Response:
        """Получне заранее загруженных заказов ИМ для отборки."""

        days_depth = 0
        start_time_slot = timezone.now() - datetime.timedelta(days=days_depth)
        start_time_slot = start_time_slot.replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        orders: List[Order] = Order.objects.filter(
            time_slot__start__gte=start_time_slot.date(), _complete=False
        )

        orders = sort_orders_by_time_and_quantity(orders)

        allowed_statuses = (OrderStatus.PICKING_WAIT, OrderStatus.PICKING, "", None)
        orders_for_response = []
        for order in orders:
            if order.status not in allowed_statuses:
                continue

            # Если параллельная отборка отключена, скрываем уже отбирающиеся заказы.
            if (
                order.status == OrderStatus.PICKING
                and not config.ESHOP_PARALLEL_PICKING_ENABLE
            ):
                continue

            source_type = order.source_type
            if isinstance(source_type, OrderSourceTypes):
                source_type = order.source_type.value

            time_slot_start = order.time_slot.start
            time_slot_end = order.time_slot.end
            orders_for_response.append(
                {
                    "ID": str(order.pk),
                    "NUMBER": order.number,
                    "STATUS": "DT",
                    "createdAt": order.created_at
                    if order.created_at
                    else start_of_day(time_slot_start),
                    "TIME_SLOTE_START": time_slot_start.strftime("%d.%m.%Y %H:%M:%S"),
                    "TIME_SLOTE_END": time_slot_end.strftime("%d.%m.%Y %H:%M:%S"),
                    "QUANTITY": len(order.order_wares),
                    "available": order.is_available_for_picking(),
                    "sourceType": source_type,
                }
            )

        serializer = ResponseAvailableOrderSerializer(
            {"data": {"orders": orders_for_response}}
        )
        return Response(serializer.data)  # type: ignore[has-type]


class OldEShopPickingView(viewsets.ViewSet):
    """Отборка интернет магазина"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    @action(detail=True)
    @handle_error()
    @get_task
    def get_cheques(self, request, task):
        """Получить чеки"""
        full = True
        cheques = []
        for order in task.orders:
            if order.cheque:
                cheques.append(dict(order=order.order_id, cheque=order.cheque))
            elif full and not order.complete:
                full = False

        return Response(
            {
                "error": False,
                "cheques": cheques,
                "prefix": SOFT_CHEQUES_PREFIX,
                "full": full,
            }
        )

    @action(detail=True)
    @handle_error()
    @get_task
    def get_task_zones(self, request, task):
        """Доступные зоны для отборки"""
        return Response(
            {
                "error": False,
                "task_zones": [
                    {
                        "taken": z["taken"],
                        "zone": ZoneSerializer(z["zone"]).data,
                    }
                    for z in task.get_available_zones(True)
                ],
            }
        )

    @action(detail=True)
    @handle_error()
    @get_task
    def post_task_zones(self, request, task):
        """Доступные зоны для отборки"""
        zones_id = request.data.get("zones_id")
        assert zones_id, "Отсутсвует параметр, zones_id"
        t = task.take_zones(zones_id)
        return Response(
            {
                "error": False,
                "task_zones": [
                    {
                        "taken": z["taken"],
                        "zone": ZoneSerializer(z["zone"]).data,
                    }
                    for z in t.get_available_zones(True)
                ],
            }
        )

    @action(detail=True)
    def get_all_statuses(self, request):
        """Получить все доступные статусы"""
        return Response(
            [dict(code=code, desc=desc) for code, desc in OrderWare.status_choice]
        )

    @action(detail=True)
    @get_task
    def get_wares(self, request, task):
        """Не отобранные товары"""

        return Response(
            {
                "error": False,
                "wares": [FullOrderSerializer(order).data for order in task.orders],
            }
        )


class OrderListViewPaginator(pagination.LimitOffsetPagination):
    default_limit = 50


@extend_schema_view(
    get=extend_schema(
        tags=["Orders"],
        parameters=[
            OpenApiParameter(
                name="status",
                type=str,
                description="Статус(ы) заказов. Можно указать несколько статусов через запятую.",
            ),
            OpenApiParameter(
                name="start_date",
                type=str,
                description="Начало периода (YYYY-MM-DDT00:00:00)",
            ),
            OpenApiParameter(
                name="end_date",
                type=str,
                description="Окончание периода (YYYY-MM-DDT00:00:00)",
            ),
        ],
    )
)
class OrderListView(generics.ListAPIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    serializer_class = OrderCompactSerializer
    pagination_class = OrderListViewPaginator

    def get_queryset(self) -> Any:
        status_filter = self.request.query_params.get("status", None)
        start_date_str = self.request.query_params.get("start_date", None)
        end_date_str = self.request.query_params.get("end_date", None)

        queryset = Order.objects.all().order_by("-time_slot.start")

        if status_filter:
            statuses = status_filter.strip().split(",")
            queryset = queryset.filter(status__in=statuses)

        if start_date_str:
            start_date = parse_datetime(start_date_str)
            queryset = queryset.filter(time_slot__start__gte=start_date)

        if end_date_str:
            end_date = parse_datetime(end_date_str)
            queryset = queryset.filter(time_slot__end__lt=end_date)

        if not (status_filter or start_date_str or end_date_str):
            queryset = queryset[:50]

        status_weights = OrderStatus.get_status_weights()
        queryset = sorted(queryset, key=lambda item: status_weights.get(item.status, 0))

        return list(queryset)

    def list(self, request: Request, *args: List, **kwargs: Dict) -> Response:
        response = super().list(request, *args, **kwargs)
        return custom_response(response.data)


class EShopOrderView(viewsets.ViewSet):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)

    @extend_schema(tags=["Orders"], responses={200: OrderCompactSerializer()})
    @action(detail=True, methods=["post"])
    @handle_error_new()
    def post_order_cheque(self, request: Request, order_pk: str) -> Response:
        """
        Создать мягкий чек заказа.
        """
        order: Order = Order.objects(pk=order_pk).first()
        if not order:
            raise NotFound(f"Заказ с идентификатором {order_pk} не существует.")

        if not order.empty_cheque():
            raise APIException(
                f"Для заказа #{order.number} уже сформирован чек: {order.cheque}"
            )

        cheque_barcode = CashboxService().create_order_cheque(order)
        if not cheque_barcode:
            raise APIException("Неизвестная ошибка при создании чека.", code="200")

        order.reload()
        return custom_response(OrderCompactSerializer(order).data)

    @extend_schema(tags=["Orders"], responses={200: OrderChequeSerializer()})
    @action(detail=True, methods=["get"])
    @handle_error_new()
    def get_order_cheque(self, request: Request, order_pk: str) -> Response:
        """
        Получить данные чека сформированного для заказа.
        """
        order: Order = Order.objects(pk=order_pk).first()
        if not order:
            raise NotFound(f"Заказ с идентификатором {order_pk} не существует.")

        if not order.cashbox_cheque:
            raise NotFound(f"У заказа #{order.number} отсутствует чек.")

        return OrderChequeSerializer(order.cashbox_cheque).data

    @extend_schema(
        tags=["Orders"],
        description="Отменяет заказ по которому не начата отборка.",
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="Идентификатор заказа.",
            ),
        ],
        responses={200: ResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def post_cancel(self, request: Request, order_pk: str) -> Response:
        order: Order = Order.objects.get_object_or_404(pk=order_pk)

        if order.source_type != OrderSourceTypes.SBERMARKET:
            raise EShopException("Разрешено отменять только заказы Сбермаркета!")

        if not order.is_available_for_picking():
            raise EShopException(
                "Заказ недоступен, возможно его взяли в работу или уже отменили!"
            )

        order.update(
            set__status=OrderStatus.CANCELED,
            set__comment=f"{order.comment} Заказ отменен пользователем: {timezone.now().isoformat()}",
        )

        return custom_response({})

    @extend_schema(
        tags=["Orders"],
        description="Получить статус заказа",
        responses={200: ResponseSerializer()},
    )
    @action(detail=True, methods=["get"])
    def get_curent_order_status(self, request: Request, pk) -> Response:
        try:
            order = Order.objects.filter(id=pk).first()
            if order.status == OrderStatus.CANCELED:
                user_id = request.query_params.get("user_id")
                picking = (
                    Picking.objects.filter(user_id=user_id, active=True)
                    .order_by("-datetime")
                    .first()
                )
                picking.active = False
                picking.save()
            return custom_response(order.get_status_display().value)
        except Exception as e:
            return Response(
                {"error": f"Заказа № {pk} не найдено: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @extend_schema(
        tags=["Orders"],
        description="Выполняет выдачу заказа.",
        parameters=[
            OpenApiParameter(
                name="user_id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="Идентификатор пользователя выполнившего выдачу заказа.",
            ),
        ],
        responses={200: ResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def post_issue(self, request: Request, pk: str) -> Response:
        order: Order = Order.objects.get_object_or_404(pk=pk)

        if order.status != OrderStatus.DELIVERY_WAIT:
            raise EShopException(
                "Невозможно выдать заказ, так как он не находится в статусе ожидания выдачи."
            )

        serializer = OrderIssueRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user_id = serializer.validated_data["user_id"]

        order.issue(user_id)
        order.update(set__status=OrderStatus.DELIVERING)
        order.reload()

        logger.info(
            f"Заказ #{order.number} успешно передан в доставку пользователем c id={user_id}."
        )

        if order.source_type == OrderSourceTypes.SHOP:
            command = DeliveringOrderStartCommand(
                key=str(order.order_id),
                order_id=str(order.order_id),
                created_by=f"HMS.{__name__}",
                source_type=order.source_type.value,
            )
            send_loyality_order_command.delay(
                BaseOrderCommandSerializer(instance=command).data
            )
        elif order.source_type in ORDER_SOURCE_MARKETPLACE:
            command = DeliveringOrderStartCommand(
                key=str(order.order_id),
                order_id=str(order.order_id),
                created_by=f"HMS.{__name__}",
                source_type=order.source_type.value,
            )
            send_marketplace_order_command.delay(
                BaseOrderCommandSerializer(instance=command).data
            )

        return custom_response(
            OrderCompactSerializer(order).data,
            message=f"Заказ #{order.number} успешно передан в доставку пользователем c id={user_id}.",
        )

    @extend_schema(
        tags=["Orders"],
        description="Выполняет расформирование заказа.",
        parameters=[
            OpenApiParameter(
                name="user_id",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description="Идентификатор пользователя выполнившего расформирование заказа.",
            ),
        ],
        responses={200: ResponseSerializer()},
    )
    @action(detail=True, methods=["post"])
    def post_unpack(self, request: Request, pk: str) -> Response:
        order: Order = Order.objects.get_object_or_404(pk=pk)

        if order.source_type != OrderSourceTypes.SBERMARKET:
            raise EShopException("Можно расформировать только заказа Сбермаркета!")

        if not order.assembled:
            raise EShopException("Заказ не скомплектован, расформирование невозможно!")

        if order.status != OrderStatus.CANCELED:
            raise EShopException(
                f"Расформировать можно только отмененный заказа! У выбранного заказа статус: {order.status}"
            )

        order.assembled = False
        order.save()
        order.reload()

        logger.info(f"Заказ #{order.number} расформирован.")

        return custom_response(
            OrderCompactSerializer(order).data,
            message=f"Заказ #{order.number} успешно расформирован.",
        )


class EShopAdminView(viewsets.ViewSet):
    """Интерфейс администратора отборки интернет магазина"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    @action(detail=True)
    @handle_error()
    def get_boxes(self, request):
        """Получение коробок по заказу"""

        order_id = request.GET.get("order_id")
        assert order_id, "Отсутсвуют параметры: order_id"
        order = Order.objects.get_order(order_id=order_id)
        data = [BoxSerializer(box).data for box in order.boxes]
        return Response(
            {
                "error": False,
                "data": data,
                "order_id": order_id,
                "complete": order.complete,
            }
        )

    @action(detail=True)
    @handle_error()
    def get_complete_orders(self, request):
        """Получить завершенные заказы"""

        limit = 200
        days_left = 1000
        min_time_slot = datetime.datetime.now() - datetime.timedelta(days=days_left)

        orders = (
            Order.objects(_complete=True, issued=False, _prepared=True)
            .filter(time_slot__start__gte=min_time_slot)
            .order_by("time_slot.start")[:limit]
        )

        return Response(
            {
                "error": False,
                "orders": [
                    OldOrderSerializer(order).data for order in orders if order.picked()
                ],
            }
        )

    @action(detail=True)
    @handle_error()
    def get_prepared_orders(self, request: Request) -> Response:
        """Получить заказы ожидающие комплектации"""
        days_offset = 7
        three_days_ago = timezone.now() - datetime.timedelta(days=days_offset)

        orders = Order.objects(
            Q(time_slot__start__gt=three_days_ago)
            & Q(status=OrderStatus.DELIVERY_PREPARE)
        )
        orders = orders.order_by("-time_slot.start")[:50]

        return Response(
            {"error": False, "orders": OrderCompactSerializer(orders, many=True).data}
        )

    @action(detail=True)
    @handle_error()
    def issue_orders(self, request: Request) -> Response:
        """Выдача заказов"""

        user_id = request.data.get("user_id")
        orders: Optional[Any] = request.data.get("orders")
        assert orders, "Отсутсвуют заказы для выдачи"
        assert user_id, "Отсутсвует параметр user_id"
        issued = []
        for order_id in orders:
            order: Order = Order.objects.get_order(order_id=str(order_id))
            if order.issue(user_id):
                issued.append(str(order_id))
        return Response(
            {"error": False, "message": "Заказы %s выданы" % ", ".join(issued)}
        )

    @action(detail=True)
    @handle_error()
    def cheque_orders(self, request):
        """Чеки выдаваемых закаов"""

        user_id = request.data.get("user_id")
        orders = request.data.get("orders")
        assert orders, "Отсутсвуют заказы для выдачи"
        assert user_id, "Отсутсвует параметр user_id"
        cheques = {}
        for order_id in orders:
            order = Order.objects.get_order(order_id=str(order_id))
            if order.complete and order.cheque:
                cheques[order.order_id] = order.cheque
        return Response({"error": False, "cheques": cheques})

    @action(detail=True)
    @handle_error()
    def prepare_order(self, request: Request) -> Response:
        serializer = PrepareOrderRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order: Order = serializer.validated_data["order"]

        order.prepare()
        order.update(set__status=OrderStatus.DELIVERY_WAIT, set___assembled=True)
        order.reload()

        return Response({"error": False, "order": OldOrderSerializer(order).data})


class EShopManagementView(viewsets.ViewSet):
    """Интерфейс администратора отборки интернет магазина"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    @action(detail=True)
    @handle_error()
    def get_orders(self, request):
        yesterday = timezone.now() - datetime.timedelta(days=1)
        orders = Order.objects(time_slot__start__gt=yesterday).all()
        return [ManagementOrderSerializer(o).data for o in orders]

    @action(detail=True)
    @handle_error()
    def delete_picking(self, request):
        picking_id = request.data.get("picking_id")
        assert picking_id, "Не указана отборка для удаления"
        picking = Picking.objects(pk=picking_id).first()
        if picking:
            picking.set_deleted()
        return True


class EShopKomtetView(viewsets.ViewSet):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    @action(
        detail=True,
        methods=[
            "get",
        ],
    )
    @handle_error_new()
    def get_cheques(self, request, dt):
        cheques = get_komtet_cheques_by_date(dt)

        return Response({"error": False, "data": {"date": dt, "cheques": cheques}})
