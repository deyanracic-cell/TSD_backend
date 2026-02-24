import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Any

import phonenumbers
from constance import config
from kafka.errors import KafkaError

from common.api1c.barcodeinfo_cache_service import BarcodeInfoCacheService
from common.cashbox.base import (
    Cashbox,
    CashboxClient,
    CashboxCompany,
    CashboxDocument,
    CashboxPosition,
    CashboxPositionMark,
)
from common.cashbox.exceptions import CashboxException
from common.cashbox.komtet import KomtetCashbox
from common.cashbox.setkit import SetkitCashbox
from common.enums import BarcodeType
from common.kafka import create_kafka_producer_from_settings
from common.setmark.exceptions import SetmarkException
from common.setmark.setmark import MarkData, ProductType, SetmarkService
from e_shop.api_1c import API1CESHOP
from e_shop.exceptions import EShopException
from e_shop.models import (
    CashboxTypes,
    Order,
    OrderCashboxDocument,
    OrderCheque,
    OrderSourceTypes,
    Picking,
    Ware,
)
from e_shop.order_returns.models import OrderReturn
from e_shop.services.cashbox.dto import (
    OrderPickingWareData,
    OrderPickingWareMark,
    PickingWarePriceData,
    PickingChequeInfo,
)
from nevada.settings import ESHOP, KAFKA_CHEQUE_TOPIC, SET_KIT_X_URL, SHOP_CODE
from nevada.settings import SHOP_GUID

logger = logging.getLogger(__name__)


cashbox_mapping: Dict[OrderSourceTypes, CashboxTypes] = {
    OrderSourceTypes.SHOP: CashboxTypes.KOMTET,
    OrderSourceTypes.OLDSHOP: CashboxTypes.SETKIT,
}


def is_setkit(cash_box_type: Optional[str]) -> bool:
    return cash_box_type is not None and cash_box_type.lower() == CashboxTypes.SETKIT


def is_komtet(cash_box_type: Optional[str]) -> bool:
    return cash_box_type is not None and cash_box_type.lower() == CashboxTypes.KOMTET


def calc_price_with_bonuses(picking_ware: PickingWarePriceData) -> Decimal:
    if picking_ware.bonus_amount:
        return round(
            (picking_ware.amount - picking_ware.bonus_amount) / picking_ware.quantity,
            2,
        )
    if picking_ware.discount_price:
        return picking_ware.discount_price
    return picking_ware.price


class CashboxService:
    @staticmethod
    def _get_order_picking_wares(order: Order) -> List[OrderPickingWareData]:
        """Извлекает отобранные товары из заказа с учетом замен."""
        order_picking_wares: List[OrderPickingWareData] = []
        for order_ware in order.order_wares:
            if order_ware.order == 0:
                continue

            for picking_ware in order_ware.ware_pickings:
                ware = picking_ware.ware
                if not ware:
                    ware = order_ware.ware

                # Штрихкод просканированной позиции, если не задан и отобранный товар совпадает с товаром заказа,
                # то можно взять шк из товара заказа.
                current_barcode = picking_ware.barcode
                if not current_barcode and ware == order_ware.ware:
                    current_barcode = order_ware.barcode

                order_picking_wares.append(
                    OrderPickingWareData(
                        ware=ware,
                        ware_code=ware.code,
                        quantity=picking_ware.quantity,
                        price=picking_ware.price,
                        discount_price=picking_ware.discount_price,
                        barcode=current_barcode or "",
                        measure=order_ware.measure,
                        amount=picking_ware.amount,
                        bonus_amount=picking_ware.bonus_amount,
                        marks=[
                            OrderPickingWareMark(mark=item.mark, quantity=item.quantity)
                            for item in picking_ware.marks
                        ],
                    )
                )
        return order_picking_wares

    @staticmethod
    def _get_order_picking_wares_from_order_return(
        order_return: OrderReturn,
    ) -> List[OrderPickingWareData]:
        order_return_wares: List[OrderPickingWareData] = []
        for order_ware in order_return.items:
            if order_ware.quantity != 0:
                original_order_items = [
                    picking_ware
                    for ware in order_return.order.order_wares
                    for picking_ware in ware.ware_pickings
                    if picking_ware.ware.id == order_ware.ware.id
                ]

                if not original_order_items:
                    continue

                original_order_item = original_order_items[0]

                order_return_wares.append(
                    OrderPickingWareData(
                        ware=order_ware.ware,
                        ware_code=order_ware.ware.code,
                        quantity=order_ware.quantity,
                        price=original_order_item.price,
                        discount_price=original_order_item.discount_price,
                        amount=original_order_item.amount,
                        bonus_amount=original_order_item.bonus_amount,
                        barcode=original_order_item.barcode or "",
                        measure=original_order_item.ware.measure,
                        marks=[
                            OrderPickingWareMark(mark=item.mark, quantity=item.quantity)
                            for item in order_ware.marks
                        ],
                    )
                )
        return order_return_wares

    @staticmethod
    def _build_cashbox_positions(
        order_picking_ware: List[OrderPickingWareData],
        source_type: OrderSourceTypes,
    ) -> List[CashboxPosition]:
        positions: List[CashboxPosition] = []
        for picking_ware in order_picking_ware:
            ware: Ware = picking_ware.ware
            ware_code = picking_ware.ware_code
            ware_vat = ware.vat.lower()
            ware_price = Decimal(picking_ware.price)
            if source_type == OrderSourceTypes.SHOP:
                ware_price = calc_price_with_bonuses(picking_ware)

            try:
                barcodeinfo_1c = BarcodeInfoCacheService.get(str(ware_code))
            except Exception as exc:
                logger.warning(
                    "Не удалось получить данные штрихкода %s из 1С: %s",
                    ware_code,
                    exc,
                )
                raise exc

            picking_ware_barcode = (
                picking_ware.barcode or ware.get_main_unit_barcode_string()
            )

            position_marks = [
                CashboxPositionMark(mark=mark_item.mark, quantity=mark_item.quantity)
                for mark_item in picking_ware.marks
            ]
            positions.append(
                CashboxPosition(
                    code=ware.code,
                    name=ware.name,
                    barcode=picking_ware_barcode,
                    measure=picking_ware.measure or "шт",
                    vat=ware_vat,
                    price=ware_price,
                    quantity=picking_ware.quantity,
                    marks=position_marks,
                    sugar_containing=barcodeinfo_1c.get("sugarСontaining", False),
                )
            )

        return positions

    def get_cashbox_positions_from_order(self, order: Order) -> List[CashboxPosition]:
        """
        Формирует список товаров чека из отобранных товаров заказа.
        :param Order order: объект заказа из которого формируется чек.
        """

        order_picking_ware = self._get_order_picking_wares(order)
        return self._build_cashbox_positions(order_picking_ware, order.source_type)

    def get_cashbox_positions_from_order_return(
        self, order_return: OrderReturn
    ) -> List[CashboxPosition]:
        """
        Формирует список товаров чека возврата.
        :param order_return: OrderReturn : объект заказа из которого формируется чек.
        """

        order_picking_ware = self._get_order_picking_wares_from_order_return(
            order_return
        )
        return self._build_cashbox_positions(
            order_picking_ware, order_return.order.source_type
        )

    @staticmethod
    def get_order_cashbox_type(order: Order) -> str:
        """Определяет тип сервиса для формирования чеков."""
        cashbox_type: Optional[CashboxTypes] = cashbox_mapping.get(order.source_type)

        if not cashbox_type:
            raise EShopException(
                f"Для типа магазина {order.source_type} не задано соответствие кассового сервиса."
            )

        return cashbox_type.lower()

    def get_cashbox_service(self, order: Order) -> Cashbox:
        cashbox_type: str = self.get_order_cashbox_type(order)

        if is_setkit(cashbox_type):
            return SetkitCashbox(SET_KIT_X_URL, SHOP_CODE)

        if is_komtet(cashbox_type) and not all(
            (config.KOMTET_SHOP_ID, config.KOMTET_SHOP_KEY, config.KOMTET_QUERY_ID)
        ):
            raise EShopException(
                message="Невозможно настроить подключение к Комтет, проверьте настройки."
            )

        if is_komtet(cashbox_type):
            return KomtetCashbox(
                config.KOMTET_SHOP_ID, config.KOMTET_SHOP_KEY, config.KOMTET_QUERY_ID
            )

        raise EShopException(
            message="Невозможно определить способ формирования чека, проверьте настройки."
        )

    def create_picking_cheques(self, picking_task: Picking) -> List[PickingChequeInfo]:
        """Создает чеки для заказов отборки."""
        if len(picking_task.orders) == 0:
            raise EShopException("В отборке остутствуют заказы")

        cheques: List[PickingChequeInfo] = []
        for order in picking_task.orders:
            if not order.picked:
                continue
            cheque = order.cheque_barcode or self.create_order_cheque(order)
            cheques.append({"order": order, "cheque": cheque})

        return cheques

    def _create_or_update_order_cheque(self, order: Order, *, update: bool) -> str:
        cashbox_type: str = self.get_order_cashbox_type(order)
        cashbox_positions: List[CashboxPosition] = (
            self.get_cashbox_positions_from_order(order)
        )
        cashbox_company: CashboxCompany = self.get_cashbox_company_from_settings()

        cashbox_client: Optional[CashboxClient] = None
        if is_komtet(cashbox_type):
            cashbox_client = self.get_cashbox_client_from_order(order)

        cashbox: Cashbox = self.get_cashbox_service(order)
        status_message = "обновлен" if update else "выгружен"
        action_message = "обновления" if update else "выгрузки"
        try:
            if update:
                cashbox_doc: CashboxDocument = cashbox.update_document(
                    order.number,
                    order.cashbox_doc.id,
                    cashbox_positions,
                    cashbox_client,
                    cashbox_company,
                )
            else:
                cashbox_doc = cashbox.create_document(
                    order.number, cashbox_positions, cashbox_client, cashbox_company
                )
            order.modify(
                cashbox_doc=OrderCashboxDocument(
                    type=cashbox_type, id=str(cashbox_doc.id)
                )
            )

            logger.info(
                f"Заказ #{order.number} {status_message} в кассовый сервис {cashbox_type}: {cashbox_doc.id}"
            )
            logger.debug(
                f"Документ кассового сервиса: {json.dumps(cashbox_doc.__dict__)}"
            )

        except CashboxException as e:
            logger.exception(
                "Ошибка %s заказа #%s в кассовом сервисе %s",
                action_message,
                order.number,
                cashbox_type,
            )
            raise EShopException(
                message=f"Ошибка {action_message} заказа в {cashbox_type}. {e.message}"
            )

        return order.cashbox_doc.id

    def create_order_cheque(self, order: Order) -> str:
        """Создание чека для выбранного заказа."""
        if order.cashbox_doc and order.cashbox_doc.is_setkit():
            raise EShopException(
                message=f"Чек уже сформирован в SetKit: {order.cashbox_doc.id}"
            )
        if order.cashbox_doc and order.cashbox_doc.is_komtet():
            raise EShopException(
                message=f"Заказ для создания чека уже отправлен в Komtet: {order.cashbox_doc.id}"
            )

        return self._create_or_update_order_cheque(order, update=False)

    def update_order_cheque(self, order: Order) -> str:
        if not order.cashbox_doc:
            raise EShopException("Для данного заказ не создан чек в кассовом сервисе")

        return self._create_or_update_order_cheque(order, update=True)

    @staticmethod
    def get_cashbox_client_from_order(order: Order) -> CashboxClient:
        """Формирует описание клиента из данных заказа."""
        if not order.client:
            raise EShopException(message="В заказе отсутствуют данные клиент.")

        client: CashboxClient = CashboxClient(**order.client.to_mongo().to_dict())

        try:
            client.phone = phonenumbers.format_number(
                phonenumbers.parse(client.phone, "RU"),
                phonenumbers.PhoneNumberFormat.E164,
            )
        except phonenumbers.phonenumberutil.NumberParseException as e:
            logger.error(e)
            raise EShopException(
                message="Данные клиента содержат ошибку: невалидный номер телефона."
            )

        return client

    @staticmethod
    def get_cashbox_company_from_settings() -> CashboxCompany:
        # TODO: реализовать хранение параметров компании в константах.
        return CashboxCompany(
            name='Общество с ограниченной ответственностью "ДВ НЕВАДА"',
            payment_address="https://shop.samberi.com/",
            place_address="РФ, 680006, Хабаровский край, г. Хабаровск, ул. Индустриальная, д. 14, каб. 24",
            inn="2723205733",
        )


def get_komtet_cheques_by_date(date: datetime) -> list:
    """Запрашивает в сервисе Комтет чеки для заказов указанного дня.

    Args:
        date (datetime): день

    Returns:
        list: список чеков за указанную дату.
    """

    date_start = date.replace(hour=0, minute=0, second=0, microsecond=0)
    date_end = date.replace(hour=23, minute=59, second=59, microsecond=999999)

    # Период поиска заказов.
    order_transfer_days_limit: int = int(ESHOP.get("ORDER_TRANSFER_DAYS_LIMIT", 0))
    orders_date_start = date_start - timedelta(order_transfer_days_limit)
    orders_date_end = date_end

    logger.info(
        f"Период поиска заказов с учетом возможного переноса заказа на несколько дней: {orders_date_start} - {orders_date_end}"
    )

    # Нужны чеки по заказам за order_transfer_days_limit дней
    orders_with_cheque = Order.objects.filter(
        cashbox_doc__type__=CashboxTypes.KOMTET,
        cashbox_doc__date__gte=orders_date_start,
        cashbox_doc__date__lte=orders_date_end,
        cashbox_cheque__exists=True,
    )

    # Дата чека должна соответствовать дню из параметров.
    komtet_cheques: List[Any] = [order.cashbox_cheque for order in orders_with_cheque]
    komtet_cheques = list(
        filter(lambda cheque: date_start <= cheque.date <= date_end, komtet_cheques)
    )

    return [cheque.data for cheque in komtet_cheques]


def get_order_cheque_from_komtet_or_none(order: Order) -> Optional[CashboxDocument]:
    """Возвращает чек заказа, полученный из Комтет."""

    komtet = KomtetCashbox(
        config.KOMTET_SHOP_ID, config.KOMTET_SHOP_KEY, config.KOMTET_QUERY_ID
    )

    komtet_doc = komtet.get_document(order.cashbox_doc.id)

    if not komtet_doc.data["task_id"]:
        return None

    cheque = komtet.get_cheque(komtet_doc.data["task_id"])
    return cheque


def get_order_return_cheque_from_komtet_or_none(
    order_return: OrderReturn,
) -> CashboxDocument:
    komtet = KomtetCashbox(
        config.KOMTET_SHOP_ID, config.KOMTET_SHOP_KEY, config.KOMTET_QUERY_ID
    )

    cheque = komtet.get_cheque(order_return.cashbox_doc_id)
    return cheque


def update_or_create_order_cheque(
    order: Order,
    cheque_id: str,
    cash_box_type: CashboxTypes,
    date: datetime,
    data: dict,
) -> OrderCheque:
    # Сохранить чек в базу.
    order_cheque = OrderCheque.objects.get_by_cheque_id_and_type_or_create(
        cheque_id, cash_box_type
    )
    order_cheque.order = order
    order_cheque.order_number = order.number
    order_cheque.order_id = order.order_id
    order_cheque.order_number = order.number
    order_cheque.date = date
    order_cheque.data = data
    order_cheque.save()

    order.cashbox_cheque = order_cheque
    order.save()

    return order_cheque


def update_or_create_order_return_cheque(
    order_return: OrderReturn,
    cheque_id: str,
    cash_box_type: CashboxTypes,
    date: datetime,
    data: dict,
) -> OrderCheque:
    order_cheque = OrderCheque.objects.get_by_cheque_id_and_type_or_create(
        cheque_id,
        cash_box_type,
    )
    order_cheque.order = order_return.order
    order_cheque.order_number = order_return.order.number
    order_cheque.order_id = order_return.order_id
    order_cheque.order_return = order_return
    order_cheque.date = date
    order_cheque.data = data
    order_cheque.save()

    order_return.cashbox_cheque = order_cheque
    order_return.save()

    return order_cheque


def send_cheques_message_to_kafka(message: dict) -> None:
    cheques_date = message["date"]

    if not message["cheques"]:
        logger.info(f"Нечего отправлять в Kafka, чеки за {cheques_date} отсутствуют.")
        return

    if not SHOP_GUID:
        logger.warning("Не заполнен GUID магазина. Выгрузка чеков не будет выполнена.")
        return

    message_key = bytes(cheques_date, encoding="utf-8")
    message_headers = [
        ("content-encoding", b"json"),
        ("shop_guid", bytes(SHOP_GUID, encoding="utf-8")),
    ]
    logging.getLogger("kafka").setLevel(logging.INFO)
    producer = create_kafka_producer_from_settings()
    try:
        # Сокрытие избыточных сообщений по взаимодействию с kafka.
        future = producer.send(
            KAFKA_CHEQUE_TOPIC, message, key=message_key, headers=message_headers
        )
        producer.flush()
        future.get(timeout=30)

        logger.info(
            f"Выполнена успешная отправка сообщения с чеками за {cheques_date} в Kafka."
        )

    except KafkaError as e:
        logger.error(f"Ошибка отправки чеков Комтет в Kafka за {cheques_date}. {e}")
        raise EShopException(message=f"Ошибка отправки данных в Kafka. {e}")
    finally:
        producer.close(timeout=30)


def create_cheques_message_for_kafka(cheques_date: datetime) -> dict:
    cheques_date = cheques_date.replace(hour=0, minute=0, second=0, microsecond=0)

    cheques = OrderCheque.objects.filter_by_cheque_day(cheques_date)
    cheques_data = [cheque.data for cheque in cheques]

    return {"date": cheques_date.isoformat(), "cheques": cheques_data}


def withdraw_marks_from_reserver_in_setmark_by_cheque(cheque: OrderCheque) -> None:
    if not config.SETMARK_ENABLE:
        logger.debug(
            "СетМарк: снятие марок с резерва по продаже не выполнено, т.к. сервис СетМарк отключен в настройках."
        )
        return

    marks = cheque.get_marks()
    marks_sold_from_reserver = []

    for mark_data in marks:
        product_code, product_mark = [mark_data["code"], mark_data["mark"]]

        barcode_data = API1CESHOP.get_barcodeinfo(product_mark)
        if barcode_data.get("error", True) or not barcode_data.get("data"):
            logger.error(
                f"СетМарк: ошибка получения данных марки (code: {product_code}, mark: {product_mark}). {barcode_data.get('mes', '')}"
            )
            continue

        if barcode_data.get("barcodetype", "") != BarcodeType.CONTROLMARK:
            logger.error(
                f"СетМарк: переданный штрихкод не является маркой честного знака ({product_mark})."
            )
            continue

        if barcode_data["data"]["code"] != product_code:
            logger.error(
                "СетМарк: код товара из чека ({}) отличается от кода товара марки ({}).".format(
                    barcode_data["data"]["code"], product_code
                )
            )
            continue

        product_mark_type = barcode_data["data"]["markedProductionType"]["code"]
        if not product_mark_type:
            logger.error(
                f"СетМарк: для товара не задан код маркируемой продукции в HMS (code: {product_code}, mark: {product_mark})."
            )
            continue

        setmark_product_type = ProductType.from_product_type_hms(product_mark_type)
        marks_sold_from_reserver.append(MarkData(product_mark, setmark_product_type))

    if not marks_sold_from_reserver:
        logger.info(
            f"СетМарк: в чеке #{cheque.cheque_id}({cheque.type}) нет марок для снятия с резерва."
        )
        return

    try:
        setmark = SetmarkService(
            config.SETMARK_URL,
            config.SETMARK_SHOP_ID,
            config.SETMARK_SHOP_INN,
            config.SETMARK_CASHBOX_ID,
        )
        setmark.confirm_sale_reserve(marks_sold_from_reserver)
        logger.debug(f"СетМарк: выполнена фиксация продажи марок по чеку {cheque}.")
    except SetmarkException as e:
        logger.error(
            f"СетМарк: не удалось зафиксировать продажу резевра марок в setmark по чеку #{cheque.cheque_id}({cheque.type}). {e}"
        )
        raise
