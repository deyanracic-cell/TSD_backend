import json
import logging

from datetime import datetime, timedelta
from typing import Optional

from celery import shared_task
from constance import config
from django.utils import timezone
from mongoengine import Q

from common.cashbox.enums import KomtetTaskStatus
from common.kafka import create_kafka_producer_from_settings
from common.user_activity.services import (
    create_message_for_kafka,
    send_message_to_kafka,
)
from e_shop.celery_worker.utils import single_instance_task
from e_shop.models import (
    CashboxTypes,
    KafkaErrorMessage,
    Order,
    OrderCheque,
    OrderSourceTypes,
    OrderSoftChequeReturn,
    OrderSoftChequeReturnStatus,
    ORDER_SOURCE_MARKETPLACE,
)
from e_shop.order_returns.models import OrderReturn
from e_shop.order_returns.services.order_return_service import OrderReturnService
from e_shop.services.cashbox import service as cashbox_service
from e_shop.services import loyality_picked_order_exporter_service
from e_shop.services.bitrix_shop_api_service import BitrixShopApi
from e_shop.services.kafka_consumer_service import SoftChequeStatusConsumerService
from e_shop.services.kafka_publisher_service import (
    KafkaPublisherServiceCheque,
    KafkaPublisherServiceChequeReturn,
)
from e_shop.services.loyality.command_sender_service import LoyalityCommandSenderService
from e_shop.services.loyality.dto import BaseOrderCommand
from e_shop.services.loyality.serializers import BaseOrderCommandSerializer
from e_shop.services.loyality_order_loader_service import LoyalityOrderLoaderService
from e_shop.services.order_loader_service import get_or_load_order
from e_shop.services.sales.operational_sales_service import (
    OperationalSalesSenderService,
    OperationalSalesService,
)
from e_shop.services.wares.wares_loader_service import WaresLoaderService
from nevada.celery import app
from nevada.settings import (
    ESHOP,
    KAFKA_CHEQUE_TOPIC,
    ESHOP_SOFT_CHEQUES_RETURN_TOPIC,
    ESHOP_CHEQUES_PROCESSING_TOPIC,
)

logger = logging.getLogger(__name__)

# TODO : перенести задачи в e_shop/background/ и разбить по модулям


@app.task
def load_komtet_cheques() -> None:
    """
    Загрузка чеков по заказам выгруженным в кассовый сервис Комтет.
    Загружаются чеки по заказам за несколько прошедших дней, количество дней определено в настройке ORDER_TRANSFER_DAYS_LIMIT.
    """
    if not config.KOMTET_SHOP_ID:
        logger.warning("Кассовый сервис Комтет не настроен, загрузка чеков прервана.")
        return

    ORDER_TRANSFER_DAYS_LIMIT = int(ESHOP.get("ORDER_TRANSFER_DAYS_LIMIT", 0))

    date = datetime.now()
    date_start = date.replace(hour=0, minute=0, second=0, microsecond=0)
    date_end = date.replace(hour=23, minute=59, second=59, microsecond=999999)

    logger.info(f"Получение чеков из Комтет за период: {date_start} - {date_end}")

    # Период поиска заказов для получения чеков.
    ORDER_TRANSFER_DAYS_LIMIT = int(ESHOP.get("ORDER_TRANSFER_DAYS_LIMIT", 0))
    orders_date_start = date_start - timedelta(ORDER_TRANSFER_DAYS_LIMIT)
    orders_date_end = date_end

    logger.info(
        f"Поиск чеков будет выполнен для заказов за последние {ORDER_TRANSFER_DAYS_LIMIT} дня(ей)."
    )

    orders_whithout_cheque = Order.objects.filter(
        Q(cashbox_doc__type__=CashboxTypes.KOMTET)
        & Q(cashbox_doc__date__gte=orders_date_start)
        & Q(cashbox_doc__date__lte=orders_date_end)
        & (Q(cashbox_cheque__exists=False) | Q(cashbox_cheque=None))
    )

    if not orders_whithout_cheque:
        logger.info("Нет заказов для получения чеков.")
        return

    for order in orders_whithout_cheque:
        cheque = cashbox_service.get_order_cheque_from_komtet_or_none(order)
        if not cheque:
            logger.info(f"По заказу {order} чек в Комтет отсутствует.")
            continue

        logger.debug(
            f"Загружен данные чека по заказу {order}: {json.dumps(cheque.data)}"
        )
        cheque_state = cheque.data.get("state", "")

        if cheque_state == KomtetTaskStatus.ERROR:
            logger.error(
                f"Чек {cheque.id} пропущен, сервиск Комтет сообщил об ошибке фискализации! Статус чека: {cheque_state}"
            )
            continue

        if cheque_state != KomtetTaskStatus.DONE:
            logger.info(
                f"Чек {cheque.id} пропущен, т.к. не имеет завершенного статуса в Комтет. Статус чека: {cheque_state}"
            )
            continue

        cheque_date = datetime.strptime(cheque.data["fiscal_data"]["t"], "%Y%m%dT%H%M")
        order_cheque = cashbox_service.update_or_create_order_cheque(
            order, cheque.id, CashboxTypes.KOMTET, cheque_date, cheque.data
        )

        send_cheque_to_kafka.delay(str(order_cheque.pk))

        logger.info(f"По заказу {order} загружен чек Комтет: {order_cheque.cheque_id}")

        withdraw_marks_from_reserver_in_setmark_by_cheque.delay(
            order_cheque.cheque_id, order_cheque.type
        )

    logger.info("Выполняем поиск возвратов заказов без чеков")

    order_return_without_cheque = OrderReturn.objects.filter(
        Q(created_at__gte=orders_date_start)
        & Q(created_at__lte=orders_date_end)
        & Q(cashbox_doc_id__exists=True)
        & (Q(cashbox_cheque__exists=False) | Q(cashbox_cheque=None))
    )

    if not order_return_without_cheque:
        logger.info("Нет возвратов заказов без чеков.")

    for order_return in order_return_without_cheque:
        cheque = cashbox_service.get_order_return_cheque_from_komtet_or_none(
            order_return
        )
        if not cheque:
            logger.info(f"По возврату {order_return} чек в Комтет отсутствует")

        logger.debug(
            f"Загружен данные чека по возврату заказа {order_return}: {json.dumps(cheque.data)}"
        )
        cheque_state = cheque.data.get("state", "")

        if cheque_state == KomtetTaskStatus.ERROR:
            logger.error(
                f"Чек {cheque.id} пропущен, сервиск Комтет сообщил об ошибке фискализации! Статус чека: {cheque_state}"
            )
            continue

        if cheque_state != KomtetTaskStatus.DONE:
            logger.info(
                f"Чек {cheque.id} пропущен, т.к. не имеет завершенного статуса в Комтет. Статус чека: {cheque_state}"
            )
            continue

        cheque_date = datetime.strptime(cheque.data["fiscal_data"]["t"], "%Y%m%dT%H%M")
        order_cheque = cashbox_service.update_or_create_order_return_cheque(
            order_return, cheque.id, CashboxTypes.KOMTET, cheque_date, cheque.data
        )

        logger.info(
            f"По возврату заказа {order_return} загружен чек Комтет: {order_cheque.cheque_id}"
        )


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def send_cheque_to_kafka(pk: str) -> None:
    """Отправка чеков облачных касс в шину данных."""
    cheque: OrderCheque = OrderCheque.objects.get(pk=str(pk))

    publisher = KafkaPublisherServiceCheque(create_kafka_producer_from_settings())
    publisher.send_cheque(config.ESHOP_CHEQUES_TOPIC, cheque)
    publisher.close()


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def send_komtet_cheques_to_kafka_for_prev_day() -> None:
    if not KAFKA_CHEQUE_TOPIC:
        logger.warning("Не задан topic для отправки чеков через Kafka")
        return

    message = cashbox_service.create_cheques_message_for_kafka(
        datetime.today() - timedelta(days=1)
    )
    cashbox_service.send_cheques_message_to_kafka(message)


@app.task
def withdraw_marks_from_reserver_in_setmark_by_cheque(
    cheque_id: str, cheque_type: CashboxTypes
) -> None:
    logger.info(f"Снятие резерва марок по чеку #{cheque_id}({cheque_type})")

    cheque = OrderCheque.objects(cheque_id=cheque_id, type=cheque_type).first()
    if cheque is None:
        logger.error(
            f"Невозможно снять резерв марок по чеку. Чек отсутствует в базе #{cheque_id}({cheque_type})."
        )

    cashbox_service.withdraw_marks_from_reserver_in_setmark_by_cheque(cheque)


@shared_task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def load_new_order(order_id: str) -> None:
    """
    Загружает новый заказ из интернет магазина по api.

    Args:
        order_id (str): Идентификатор заказа для загрузки.

    Returns:
        Order or None: Объект заказа, если успешно загружен, в противном случае None.
    """
    order = Order.objects.filter(order_id=order_id).first()
    if order:
        logger.info(f"Загрузка заказов ИМ.  Заказ #{order_id} уже есть в базе.")

    logger.info(f"Загрузка заказов ИМ. Получение заказа #{order_id}")

    order = get_or_load_order(order_id)

    logger.info(f"Загрузка заказов ИМ. Заказ #{order_id} успешно загружен.")


@shared_task(max_retries=3, default_retry_delay=60)
def load_orders_from_eshop() -> None:
    ORDER_STATUS_PICKING_WAIT = "DT"

    shop_orders = BitrixShopApi.get_orders()
    shop_orders = {
        idx: data
        for idx, data in shop_orders.items()
        if data["STATUS"] == ORDER_STATUS_PICKING_WAIT
    }
    shop_orders_idx = [str(key) for key in shop_orders.keys()]

    orders = Order.objects.filter(order_id__in=shop_orders_idx)
    orders_idx = [order.order_id for order in orders]

    new_orders_idx = list(set(shop_orders_idx) - set(orders_idx))

    logger.info(f"Загрузка заказов ИМ. Найдено новых заказов: {len(new_orders_idx)}")

    for order_id in new_orders_idx:
        load_new_order.apply_async(args=(order_id,))
        logger.info(f"Загрузка заказов ИМ. Запущена загрузка заказа #{order_id}")


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def send_picked_order_to_kafka(order_pk: str) -> None:
    loyality_picked_order_exporter_service.export_picked_order_to_kafka(order_pk)


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def send_picked_marketplace_order_to_kafka(order_pk: str) -> None:
    """Отправляет результаты отборки по заказу с маркетплейса в Kafka."""
    loyality_picked_order_exporter_service.export_picked_marketplace_order_to_kafka(
        order_pk
    )


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def load_loyality_orders() -> None:
    logger.info("Старт задания загрузки заказов нового ИМ.")
    loader = LoyalityOrderLoaderService(config.ESHOP_ORDERS_TOPIC)
    loader.load()
    logger.info("Загрузка заказов нового ИМ завершена.")


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def retry_failed_loyality_order_loads():
    """
    Повторная обработка ошибочных сообщений загрузки заказов из Kafka.
    """
    _RETRY_ORDERS_TOPICS = (
        config.ESHOP_ORDERS_TOPIC,
        config.ESHOP_MARKETPLACE_ORDERS_TOPIC,
    )
    for topic_name in _RETRY_ORDERS_TOPICS:
        _retry_load_orders(topic_name)


def _retry_load_orders(topic_name: str) -> None:
    # Получаем все не обработанные сообщения только для нужного топика
    logger.info(
        f"Старт повторной обработки ошибочных сообщений из kafka по топику {topic_name}."
    )
    failed_messages = KafkaErrorMessage.objects(
        processed=False, topic=topic_name
    ).order_by("created_at")
    if not failed_messages:
        logger.info(
            f"По топику {topic_name} нет ошибочных сообщений. Обработка завершена."
        )
        return

    loader = LoyalityOrderLoaderService(topic_name)
    logger.info(
        f"По топику {topic_name} найдено {len(failed_messages)} ошибочных сообщений."
    )

    for msg in failed_messages:
        loader.retry_handle_record_value(msg)


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def load_marketplace_orders() -> None:
    logger.info("Старт задания загрузки заказов маркетплейсов.")
    loader = LoyalityOrderLoaderService(config.ESHOP_MARKETPLACE_ORDERS_TOPIC)
    loader.load()
    logger.info("Загрузка заказов с маркетплейсов завершена.")


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def send_loyality_order_command(command_as_dict: dict) -> None:
    deserializer = BaseOrderCommandSerializer(data=command_as_dict)
    deserializer.is_valid(raise_exception=True)

    command: BaseOrderCommand = deserializer.validated_data
    order_pk = str(command.key)

    logger.info(f"Отправка команды {command.name} по заказу {order_pk}")
    logger.debug(f"Команда: {command}")

    order: Optional[Order] = Order.objects.get_by_order_id_or_none(order_pk)
    if order is None:
        logger.warning(
            f"Отправка команды невозможна. Заказ id={order_pk} отсутствует в базе."
        )
        return
    elif order.source_type != OrderSourceTypes.SHOP:
        logger.warning(
            f"Отправка команды невозможна. Заказ id={order_pk} не является заказом нового интернет-магазина."
        )
        return

    sender = LoyalityCommandSenderService(
        config.ESHOP_COMMANDS_TOPIC, create_kafka_producer_from_settings()
    )
    sender.send_command(command)
    sender.close()

    logger.info(f"Команда {command.name} по заказ id={order_pk} успешно отправлена.")


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def send_marketplace_order_command(command_as_dict: dict) -> None:
    deserializer = BaseOrderCommandSerializer(data=command_as_dict)
    deserializer.is_valid(raise_exception=True)

    command: BaseOrderCommand = deserializer.validated_data
    order_pk = str(command.key)

    logger.info(f"Отправка команды {command.name} по заказу {order_pk}")
    logger.debug(f"Команда: {command}")

    order: Optional[Order] = Order.objects.get_by_order_id_or_none(order_pk)
    if order is None:
        logger.warning(
            f"Отправка команды невозможна. Заказ id={order_pk} отсутствует в базе."
        )
        return
    elif order.source_type not in ORDER_SOURCE_MARKETPLACE:
        logger.warning(
            f"Отправка команды невозможна. Заказ id={order_pk} не является заказом маркетплейса."
        )
        return

    sender = LoyalityCommandSenderService(
        config.ESHOP_MARKETPLACE_COMMANDS_TOPIC, create_kafka_producer_from_settings()
    )
    sender.send_command(command)
    sender.close()

    logger.info(f"Команда {command.name} по заказ id={order_pk} успешно отправлена.")


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
@single_instance_task(lock_key="load_wares_from_1c")
def load_wares_from_1c() -> None:
    if not config.WARES_LOAD_ENABLE:
        logger.warning("Загрузка товаров отключена (WARES_LOAD_ENABLE=False)")
        return

    loader = WaresLoaderService(config.WARES_LOAD_TOPIC)
    loader.load()


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def retry_failed_wares_loads():
    """
    Повторная обработка ошибочных сообщений загрузки товаров из Kafka.
    """
    topic_name = config.WARES_LOAD_TOPIC
    logger.info(
        f"Старт повторной обработки ошибочных сообщений товаров из kafka по топику {topic_name}."
    )

    failed_messages = KafkaErrorMessage.objects(
        processed=False, topic=topic_name
    ).order_by("created_at")

    if not failed_messages:
        logger.info(
            f"По топику {topic_name} нет ошибочных сообщений. Обработка завершена."
        )
        return

    loader = WaresLoaderService(topic_name)
    logger.info(
        f"По топику {topic_name} найдено {len(failed_messages)} ошибочных сообщений."
    )

    for msg in failed_messages:
        loader.retry_handle_record_value(msg)


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def export_operational_sales() -> None:
    if not config.OPERATIONAL_SALES_ENABLE:
        logger.warning("Выгрузка оперативных остатков отключена, задание завершено.")
        return

    date = timezone.now().astimezone()
    sales = OperationalSalesService.get_sales(date)

    producer = create_kafka_producer_from_settings()
    sender = OperationalSalesSenderService(config.OPERATIONAL_SALES_TOPIC, producer)
    sender.send(sales)


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def send_soft_return_cheque_to_kafka(pk: str) -> None:
    if not ESHOP_SOFT_CHEQUES_RETURN_TOPIC:
        logger.warning("Не задан topic для отправки мягких чеков возврата через Kafka")
        return

    cheque_return: OrderSoftChequeReturn = OrderSoftChequeReturn.objects.get(pk=str(pk))

    publisher = KafkaPublisherServiceChequeReturn(create_kafka_producer_from_settings())
    publisher.send_cheque(ESHOP_SOFT_CHEQUES_RETURN_TOPIC, cheque_return)
    publisher.close()


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def load_soft_return_cheque_status_from_kafka() -> None:
    if not ESHOP_CHEQUES_PROCESSING_TOPIC:
        logger.warning(
            "Не задан topic для загрузки статусов обработки мягких чеков возврата через Kafka"
        )
        return

    loader = SoftChequeStatusConsumerService(ESHOP_CHEQUES_PROCESSING_TOPIC)
    loader.load()


@app.task(max_retries=5, default_retry_delay=60, autoretry_for=(Exception,))
def load_cheque_return_to_komtet():
    from e_shop.order_returns.services import order_return_cheque_service

    cheques = OrderSoftChequeReturn.objects.get_by_status(
        OrderSoftChequeReturnStatus.SUCCESS
    )

    for cheque in cheques:
        try:
            task_id = order_return_cheque_service.create_return_cheque(
                cheque.order_return
            )
            cheque.update(status=OrderSoftChequeReturnStatus.DONE)
            cheque.reload()
            cheque.order_return.update(cashbox_doc_id=task_id)
        except Exception as e:
            logger.error(f"Ошибка при отправке чеков на фискализацию: {e}")


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def send_users_activity_to_kafka_for_prev_day() -> None:
    if not config.REPORT_USERS_ACTIVITY_TOPIC:
        logger.warning(
            "Не задан topic для отправки активностей пользователей через Kafka"
        )
        return

    message = create_message_for_kafka(datetime.today() - timedelta(days=1))
    send_message_to_kafka(message)


@app.task(max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def send_order_returns_to_kafka_for_prev_day() -> None:
    if not config.REPORT_ORDER_RETURNS_TOPIC:
        logger.warning(
            "Не задан topic для отправки активностей пользователей через Kafka"
        )
        return

    message = OrderReturnService.create_order_returns_message_for_kafka(
        datetime.today() - timedelta(days=1)
    )
    OrderReturnService.send_order_returns_message_to_kafka(message)
