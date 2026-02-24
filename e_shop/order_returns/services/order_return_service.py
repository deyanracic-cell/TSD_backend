import logging
from datetime import timedelta, datetime
from decimal import Decimal
from typing import Union, List

from constance import config
from kafka.errors import KafkaError

from common.helpers import start_of_day
from common.kafka import create_kafka_producer_from_settings
from e_shop.exceptions import EShopException
from e_shop.models import Order, Ware, Picking, WarePicking
from e_shop.order_returns.models import OrderReturn, OrderReturnStatus
from e_shop.services.cashbox.dto import PickingWarePriceData
from e_shop.services.cashbox.service import calc_price_with_bonuses
from hms_auth.models import HMSUser
from nevada.settings import SHOP_GUID, SHOP_CODE

logger = logging.getLogger(__name__)


class OrderReturnService:
    @staticmethod
    def create(order: Order, user: HMSUser) -> OrderReturn:
        if not OrderReturnService._is_returnable_order(order):
            raise EShopException(
                f"Заказ №{order.number} невозможно вернуть, прошло слишком много дней."
            )

        active_order_return = (
            OrderReturnService.get_active_order_return_by_order_or_none(order)
        )
        if active_order_return is not None:
            raise EShopException(
                f"Нельзя создать возврат заказа, т.к. уже существует активный возврат (id={active_order_return.pk})"
            )

        order_return = OrderReturn(
            order=order,
            user=user,
            status=OrderReturnStatus.PROCESSING,
            reason="",
        )
        order_return.save()

        return order_return

    @staticmethod
    def _is_returnable_order(order: Order) -> bool:
        """
        Проверяет возможность возврата заказа. Заказ можно вернуть, если с момента его создания прошло дней меньше,
        чем задано в константе ESHOP_ORDER_RETURN_DAYS_LIMIT.
        """
        start_date = datetime.now() - timedelta(
            days=int(config.ESHOP_ORDER_RETURN_DAYS_LIMIT)
        )
        start_date = start_of_day(start_date)

        is_returnable = order.time_slot.start >= start_date

        return is_returnable

    @staticmethod
    def get_active_order_return_by_order_or_none(
        order: Order,
    ) -> Union[OrderReturn, None]:
        active_statuses = (
            OrderReturnStatus.AVAILABLE,
            OrderReturnStatus.ERROR,
            OrderReturnStatus.PROCESSING,
            OrderReturnStatus.PAYMENT_PROCESSING,
            OrderReturnStatus.PAUSE,
        )
        return (
            OrderReturn.objects.filter(order=order, status__in=active_statuses)
            .order_by("-created_at")
            .first()
        )

    @staticmethod
    def add_or_update_item(
        order_return: OrderReturn, ware: Ware, quantity: Decimal
    ) -> OrderReturn:
        # Товара нет в заказе.
        order_ware = order_return.order.find_order_ware(ware)
        if order_ware is None:
            raise EShopException(f"Товар '{ware}' отсутствует в заказе.")

        # Попытка вернуть больше, чем было продано.
        return_item = order_return.get_item_by_ware_or_none(ware)
        return_item_quantity = return_item.quantity if return_item else Decimal("0.000")
        return_item_quantity = quantity

        if order_ware.order < return_item_quantity:
            raise EShopException(
                f"Товар '{ware}' нельзя вернуть. Продано: {order_ware.order}, возвращаете: ({return_item_quantity})."
            )

        mark = None
        marks_to_return_count = (
            int(return_item_quantity) + len(order_ware.marks) - int(order_ware.order)
        )
        if marks_to_return_count > 0:
            mark = order_ware.marks[marks_to_return_count - 1]

        order_return.add_or_update_item(ware, quantity, mark)
        order_return.save()

        return order_return

    @staticmethod
    def cancel(order_return: OrderReturn) -> OrderReturn:
        order_return.status = OrderReturnStatus.CANCELED
        order_return.save()
        return order_return

    @staticmethod
    def change_status(
        order_return: OrderReturn, new_status: OrderReturnStatus
    ) -> OrderReturn:
        order_return.status = new_status
        order_return.save()
        return order_return

    @staticmethod
    def create_order_returns_message_for_kafka(date: datetime):
        order_returns = OrderReturn.objects.get_orders_by_day(date)
        message = OrderReturnService._generate_message(order_returns)
        return {"date": date.isoformat(), "order_returns": message}

    @staticmethod
    def send_order_returns_message_to_kafka(message):
        if not message["order_returns"]:
            logger.info(
                f"Нечего отправлять. Возвраты за {message['date']} отсутствуют."
            )

        if not SHOP_GUID:
            logger.warning(
                "Не заполнен GUID магазина. Выгрузка возвратов не будет выполнена."
            )
            return

        message_key = bytes(message["date"], encoding="utf-8")
        message_headers = [
            ("content-encoding", b"json"),
            ("shop_guid", bytes(SHOP_GUID, encoding="utf-8")),
        ]
        # Сокрытие избыточных сообщений по взаимодействию с kafka.
        logging.getLogger("kafka").setLevel(logging.INFO)

        producer = create_kafka_producer_from_settings()
        try:
            future = producer.send(
                config.REPORT_ORDER_RETURNS_TOPIC,
                message,
                key=message_key,
                headers=message_headers,
            )
            producer.flush()
            future.get(timeout=30)

            logger.info(
                f"Выполнена успешная отправка возвратов за {message['date']} в Kafka."
            )

        except KafkaError as e:
            logger.error(f"Ошибка отправки возвратов в Kafka за {message['date']}. {e}")
            raise EShopException(message=f"Ошибка отправки данных в Kafka. {e}")
        finally:
            producer.close(timeout=30)

    @staticmethod
    def _build_price_data(picking_ware: WarePicking) -> PickingWarePriceData:
        return PickingWarePriceData(
            quantity=picking_ware.quantity,
            amount=picking_ware.amount,
            bonus_amount=picking_ware.bonus_amount,
            discount_price=picking_ware.discount_price,
            price=picking_ware.price,
        )

    @staticmethod
    def _generate_message(order_returns: List[OrderReturn]) -> List[dict]:
        result = [
            {
                "order_date": order_return.order.created_at.isoformat(),
                "order_number": order_return.order.number,
                "shop_id": SHOP_GUID,
                "shop_code": SHOP_CODE,
                "picker": Picking.objects.get_picking_by_order(
                    order_return.order
                ).user_id,
                "manager": order_return.user.UserName,
                "items": [
                    {
                        "category": item.ware.segment,
                        "code": item.ware.code,
                        "name": item.ware.name,
                        "price": calc_price_with_bonuses(
                            OrderReturnService._build_price_data(
                                order_return.order.get_picking_ware(item.ware)
                            )
                        ),
                    }
                    for item in order_return.items
                ],
            }
            for order_return in order_returns
        ]

        return result
