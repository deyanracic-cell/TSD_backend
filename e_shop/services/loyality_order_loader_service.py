import datetime
import json
import logging
from typing import Any, List, Optional

import e_shop.background.cheques as cheques_tasks

from constance import config

from common.exceptions import BaseCrititcalError
from common.helpers import send_mail
from common.kafka import LoaderService
from common.kafka_mixins import ErrorHandlingMixin
from common.kafka_utils import get_record_value
from common.loyality import dto
from common.loyality.serializers import LoyalityOrderSerializer
from e_shop import models
from e_shop.exceptions import EShopOrderLoadWareException
from e_shop.models import (
    AnalogWare,
    Order,
    OrderClient,
    OrderSourceTypes,
    OrderStatus,
    OrderWare,
    Ware,
    WarePicking,
    ORDER_SOURCE_MARKETPLACE,
)
from nevada.settings import SHOP_GUID

logger = logging.getLogger(__name__)
# Сокрытие избыточных сообщений по взаимодействию с kafka.
logging.getLogger("kafka").setLevel(logging.INFO)


class LoyalityOrderLoaderService(ErrorHandlingMixin, LoaderService[Order]):
    """Сервис загрузки заказов лояльности из Kafka."""

    def _handle_record(self, record: Any) -> Optional[Order]:
        """Обработка сообщения из кафки через миксин с error handling."""
        return self._handle_record_safe(record)

    def _on_processing_error(self, error: Exception, record: Any) -> None:
        """
        Hook для специфичной обработки ошибок заказов.
        Отправляет email уведомление при критических ошибках.
        """
        if isinstance(error, EShopOrderLoadWareException):
            self._notify_order_load_error(str(error))

    def _process_record_value(self, record: Any) -> Optional[Order]:
        """
        Общая логика обработки record.value для Kafka сообщений.
        """
        record_value = get_record_value(record)
        order_data = json.loads(record_value)
        deserializer = LoyalityOrderSerializer(data=order_data)
        deserializer.is_valid(raise_exception=True)
        loyality_order: dto.LoyalityOrder = deserializer.validated_data
        order: Optional[Order] = self._create_or_update_order(loyality_order)
        if order is None:
            return None
        if self._is_delivery_wait_order(order):
            cheques_tasks.create_loyality_order_cheque.delay(str(order.pk))
        return order

    def _is_delivery_wait_order(self, order: Optional[Order]) -> bool:
        if not order:
            return False
        return order.source_type == OrderSourceTypes.SHOP and order.status in (
            OrderStatus.DELIVERY_WAIT,
            OrderStatus.ISSUE_WAIT,
        )

    def _notify_order_load_error(self, message: str) -> None:
        """Отправка email-уведомления о критической ошибке загрузки заказа."""
        emails = [
            email
            for email in [
                config.ORDER_LOAD_ERRORS_DESTINATION_1,
                config.ORDER_LOAD_ERRORS_DESTINATION_2,
                config.ORDER_LOAD_ERRORS_DESTINATION_3,
                config.ORDER_LOAD_ERRORS_DESTINATION_4,
                config.ORDER_LOAD_ERRORS_DESTINATION_5,
            ]
            if email
        ]
        if emails:
            send_mail(send_to=emails, subject="Ошибка загрузки заказа", message=message)

    def _create_or_update_order(
        self, loyality_order: dto.LoyalityOrder
    ) -> Optional[Order]:
        """Создание заказа в базе или обновление его данных."""
        order: Optional[Order]
        if loyality_order.shop_id.lower() != SHOP_GUID:
            logger.debug(
                f"Обработка заказа #{loyality_order.number}. Заказ пропущен, т.к. предназначен для другого магазниа."
            )
            source_type = OrderSourceTypes.SHOP
            return None
        else:
            source_type = loyality_order.source_type

        if (
            loyality_order.next_status == dto.OrderStatus.DELIVERY_WAIT.value
            and loyality_order.next_status_processing == dto.OrderProcessingStatus.ERROR
        ):
            # Обновление статусов заказа при ошибке обработки отборки на стороне бэка ИМ

            order = Order.objects.get_by_order_id_or_none(loyality_order.id)
            if order is None:
                raise BaseCrititcalError(f"Не найден заказ {loyality_order.id}")

            order.update(
                set__status=OrderStatus.DELIVERY_WAIT_ERROR,
                set__status_error_description=loyality_order.next_status_message,
            )
            order.reload()

            return order
        elif loyality_order.next_status_processing != dto.OrderProcessingStatus.DONE:
            logger.warning(
                f"Сообщение по заказу #{loyality_order.number} пропущено (статус сообщения: {loyality_order.next_status_processing})"
            )
            if (
                loyality_order.status == OrderStatus.CANCELED
                or loyality_order.status == OrderStatus.DONE
            ):
                pass
            else:
                return None

        order = Order.objects.get_by_order_id_or_none(loyality_order.id)

        # TODO временное решение (не учтен кейс отмены заказа во время отборки)
        if (
            order
            and order.status == OrderStatus.PICKING
            and order.source_type not in ORDER_SOURCE_MARKETPLACE
        ):
            logger.warn(
                f"Обработка заказа #{order.number}. Обновление заказа заблокировано, т.к. заказ обработан или взят в отборку."
            )
            if (
                loyality_order.status == OrderStatus.CANCELED
                or loyality_order.status == OrderStatus.DONE
            ):
                pass
            else:
                return order

        new_order_status = get_order_status(loyality_order.status)

        if order and order.status > new_order_status:
            logger.warn(
                f"Обработка заказа #{order.number}. Обновление заказа заблокировано, т.к. текущий статус заказа {order.status} имеет больший вес статуса {new_order_status} выгруженного заказа."
            )
            return None

        client = self._create_order_client(loyality_order)
        is_self_delivery = loyality_order.delivery_method == dto.DeliveryMethods.SELF
        if not order:
            order_wares = self._create_order_wares(loyality_order)
            order = Order(
                number=loyality_order.number,
                weight=0,
                time_slot=loyality_order.get_timeslot(),
                replacement_method=models.ReplacementMethods[
                    loyality_order.replacement_method
                ],
                route_id=0,
                order_id=loyality_order.id,
                order_wares=order_wares,
                url="",
                comment=loyality_order.comment,
                self_delivery=is_self_delivery,
                delivery_price=loyality_order.delivery_price,
                service_price=loyality_order.service_price,
                client=client,
                source_type=source_type,
                status=new_order_status,
            )
            order.save()
        else:
            order.update(
                set__number=loyality_order.number,
                set__time_slot=loyality_order.get_timeslot(),
                set__replacement_method=models.ReplacementMethods[
                    loyality_order.replacement_method
                ],
                set__comment=loyality_order.comment,
                set__self_delivery=is_self_delivery,
                set__delivery_price=loyality_order.delivery_price,
                set__service_price=loyality_order.service_price,
                set__client=client,
                set__source_type=source_type,
                set__status=new_order_status,
            )
            order.reload()

            self._update_order_wares(order, loyality_order)
            order.save()

        order.reload()
        return order

    def _create_order_client(self, loyality_order: dto.LoyalityOrder) -> OrderClient:
        client = {
            "name": loyality_order.user.name,
            "email": loyality_order.user.email,
            "phone": loyality_order.user.phone,
            "address": str(loyality_order.address),
        }
        return OrderClient(**client)

    def _create_order_wares(self, loyality_order: dto.LoyalityOrder) -> List[OrderWare]:
        order_wares = []
        for product in loyality_order.products:
            order_ware = self._create_order_ware_from_product(product, loyality_order)
            order_wares.append(order_ware)

        return order_wares

    def _create_order_ware_from_product(
        self, product: dto.OrderProduct, loyality_order: dto.LoyalityOrder
    ) -> OrderWare:
        ware = Ware.objects.get_by_code(product.code)
        if not ware:
            raise EShopOrderLoadWareException(
                f"Загрузка заказа #{loyality_order.number} магазина #{SHOP_GUID}:  не удалось получить данные товара {product.code} - {product.name}"
            )

        self._update_ware_picture_from_product(ware, product)

        analogs: List[AnalogWare] = []
        for replacement_product in product.replacement:
            replacement_ware = Ware.objects.get_by_code(replacement_product.code)
            if not replacement_ware:
                raise EShopOrderLoadWareException(
                    f"Загрузка заказа #{loyality_order.number} магазина #{SHOP_GUID}: не удалось получить данные товара замены - {replacement_product.code} - {replacement_product.name}"
                )

            self._update_ware_picture_from_product(
                replacement_ware, replacement_product
            )

            analogs.append(
                AnalogWare(ware=replacement_ware, price=replacement_product.price)
            )

        return OrderWare(
            ware=ware,
            required=product.required,
            quantity=product.quantity,
            measure=ware.measure,
            price=product.price,
            discount_price=product.discount_price,
            amount=product.amount,
            bonus_amount=product.bonus_amount,
            analogs=analogs,
        )

    def _update_ware_picture_from_product(
        self, ware: Ware, product: dto.OrderProductBaseModel
    ) -> None:
        if not ware or not product.image:
            return

        ware.update(set__picture=product.image)
        ware.reload()

    def _update_order_wares(
        self, order: Order, loyality_order: dto.LoyalityOrder
    ) -> None:
        for product in loyality_order.products:
            self._update_order_ware(order, product)

        self._update_ware_pickings_price(order, loyality_order)

    def _update_order_ware(self, order: Order, product: dto.OrderProduct) -> None:
        """
        Логика обновления данных товара заказа, из-за "особенностей" моделей, должна учитывать
        данные отобранных товаров. Поэтому поиск позиции для обновления данных выполняется вначале
        по основному списку, а затем по списку отобранных позиций товара.
        Обновляется только цена (всегда) и количество (если отборка еще не выполнена).
        """
        can_update_quantity = order.status < OrderStatus.PICKING_WAIT

        order_ware = self._find_order_ware_by_code_or_none(order, product.code)
        if not order_ware:
            return

        order_ware.price = product.price
        order_ware.discount_price = product.discount_price
        order_ware.amount = product.amount
        order_ware.bonus_amount = product.bonus_amount

        if can_update_quantity:
            order_ware.quantity = product.quantity

    def _update_ware_pickings_price(
        self, order: Order, loyalyti_order: dto.LoyalityOrder
    ) -> None:
        allowed_price_update_statuses = (
            OrderStatus.DELIVERY_PREPARE,
            OrderStatus.DELIVERY_WAIT,
            OrderStatus.ISSUE_WAIT,
            OrderStatus.DELIVERY_WAIT_ERROR,
            OrderStatus.DELIVERY_PREPARE,
        )
        if order.status not in allowed_price_update_statuses:
            return

        for order_ware in order.order_wares:
            ware_picking: WarePicking
            for ware_picking in order_ware.ware_pickings:
                product = loyalyti_order.get_product_by_code_or_none(
                    ware_picking.ware.code
                )
                if not product:
                    raise BaseCrititcalError(
                        f"В полученном заказе отсутствуют данные ранее отобранного товара #{ware_picking.ware.code}"
                    )

                ware_picking.price = product.price
                ware_picking.discount_price = product.discount_price
                ware_picking.amount = product.amount
                ware_picking.bonus_amount = product.bonus_amount

    def _find_order_ware_by_code_or_none(
        self, order: Order, ware_code: str
    ) -> Optional[OrderWare]:
        for order_ware in order.order_wares:
            if order_ware.ware.code == ware_code:
                return order_ware
        return None


def _update_ware_picture(ware: Ware, images: List[str]) -> None:
    if not images:
        return
    ware.modify(picture=images[0])


def _timeslot_to_datetime(timeslot: dto.OrderTimeSlot) -> datetime.datetime:
    return datetime.datetime.strptime(
        f"{timeslot.date} {timeslot.begin}", "%Y-%m-%d %H:%M"
    )


def get_order_status(status: dto.OrderStatus) -> OrderStatus:
    status_mapping = {
        dto.OrderStatus.NEW: OrderStatus.NEW,
        dto.OrderStatus.PAID: OrderStatus.PAID,
        dto.OrderStatus.PICKING_WAIT: OrderStatus.PICKING_WAIT,
        dto.OrderStatus.PICKING: OrderStatus.PICKING,
        dto.OrderStatus.DELIVERY_WAIT: OrderStatus.DELIVERY_WAIT,
        dto.OrderStatus.ISSUE_WAIT: OrderStatus.ISSUE_WAIT,
        dto.OrderStatus.DELIVERING: OrderStatus.DELIVERING,
        dto.OrderStatus.DELIVERED: OrderStatus.DELIVERED,
        dto.OrderStatus.CANCELED: OrderStatus.CANCELED,
        dto.OrderStatus.DONE: OrderStatus.DONE,
    }

    return status_mapping[status]
