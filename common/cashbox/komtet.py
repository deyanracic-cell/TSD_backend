from __future__ import annotations

import base64
import dataclasses
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional

from komtet_kassa_sdk.v2 import (
    Check,
    Client,
    Intent,
    PaymentMethod,
    PaymentObject,
    PaymentType,
    Position,
    TaxSystem,
    VatRate,
    MeasureTypes,
)
from requests.exceptions import HTTPError

from common.cashbox.base import CashboxChequePayment
from nevada.settings import PROJECT_ROUNDING
from .base import (
    Cashbox,
    CashboxClient,
    CashboxCompany,
    CashboxDocument,
    CashboxPosition,
    CashboxSellReturnCheque,
)
from .exceptions import CashboxDocumentNotFoundException, CashboxException

logger = logging.getLogger(__name__)


def handle_http_exceptions(fn: Callable) -> Callable:
    """Декоратор обработки http ошибок при запросе к кассовому сервису."""
    from functools import wraps

    @wraps(fn)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Callable:
        try:
            return fn(self, *args, **kwargs)

        except HTTPError as e:
            logger.error(e)

            if e.response.status_code in (422, 403, 404):
                error_info = e.response.json()
                logger.error(error_info)

                message = f"КОМТЕТ: {error_info.get('title', '')}. {error_info.get('description', '')} (HTTP: {e.response.status_code})"
                raise CashboxException(message)

            raise CashboxException(
                f"Неизвестная ошибка от КОМТЕТ (см. логи). HTTP: {e.response.status_code}"
            )

    return wrapper


class KomtetCashbox(Cashbox, CashboxSellReturnCheque):
    def __init__(self, shop_id: str, shop_key: str, query_id: str) -> None:
        self.shop_id, self.shop_key, self.query_id = shop_id, shop_key, query_id
        self.connect = Client(self.shop_id, self.shop_key)

    @handle_http_exceptions
    def create_document(
        self,
        id: str,
        positions: list[CashboxPosition],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> CashboxDocument:
        """Создает заказ в системе комтет."""

        order_komtet = self._create_order(
            external_id=id, positions=positions, client=client, company=company
        )

        response = self.connect.create_order(order_komtet)
        return CashboxDocument(id=response.id, type="komtet", data=response._asdict())

    @handle_http_exceptions
    def update_document(
        self,
        order_id: str,
        document_id: str,
        positions: List[CashboxPosition],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> CashboxDocument:
        order_komtet = self._create_order(
            external_id=order_id, positions=positions, client=client, company=company
        )

        response = self.connect.update_order(int(document_id), order_komtet)
        return CashboxDocument(id=response.id, type="komtet", data=response._asdict())

    @handle_http_exceptions
    def get_document(self, id: str) -> CashboxDocument:
        """Получение данных документа из сервиса Комтет."""
        response = self.connect.get_order_info(id)
        return CashboxDocument(id=id, type="komtet", data=response._asdict())

    @handle_http_exceptions
    def get_cheque_by_document_id(self, id: str) -> CashboxDocument:
        """Поиск данных чека по номеру кассового документа."""
        doc = self.get_document(id)
        task_id = doc.data.get("task_id", None)
        if not task_id:
            raise CashboxDocumentNotFoundException(
                f"Для документа {id} чек отсутствует."
            )

        return self.get_cheque(task_id)

    @handle_http_exceptions
    def get_cheque(self, id: str) -> CashboxDocument:
        """Запрос данных чека."""
        response = self.connect.get_task_info(id)
        return CashboxDocument(id=id, type="komtet", data=response._asdict())

    def create_sell_return_cheque(
        self,
        id: str,
        positions: List[CashboxPosition],
        payments: List[CashboxChequePayment],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> Any:
        return self.__create_cheque(
            id,
            Intent.RETURN,
            positions,
            payments,
            client,
            company,
        )

    def _komtet_client(self, client: CashboxClient) -> dict:
        return dataclasses.asdict(client)

    def _komtet_company(self, company: CashboxCompany) -> dict:
        """Создает словарь с описанием компании в формате КОМТЕТ."""
        komtet_company = dataclasses.asdict(company)
        komtet_company["sno"] = 0  # ОСН
        return komtet_company

    @classmethod
    def _sanitized_order_for_log(cls, order_komtet: dict) -> dict:
        sanitized = dict(order_komtet)
        sanitized["client"] = "Скрыто"
        return sanitized

    def _create_order(
        self,
        external_id: str,
        positions: List[CashboxPosition],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> dict:
        order_items = self._create_order_items(positions)
        order_komtet = {
            "external_id": external_id,  # номер заказа
            # 'prepayment': 200, # сумма предоплаты
            "is_pay_to_courier": True,  # оплата курьеру
            "payment_type": "cash",
            # card - [Тег: 1081] оплата безналичными (по умолчанию) cash - [Тег: 1031] оплата наличными
            "state": "new",
            "date_start": datetime.today().strftime(r"%d.%m.%Y %H:%M"),
            "date_end": (datetime.today() + timedelta(days=3)).strftime(
                r"%d.%m.%Y %H:%M"
            ),
            "items": order_items,
            "client": self._komtet_client(client),
            "company": self._komtet_company(company),
        }

        log_payload = self._sanitized_order_for_log(order_komtet)
        logger.debug(
            "Комтет: тело запроса create/update order: %s",
            json.dumps(log_payload, ensure_ascii=True),
        )
        return order_komtet

    def _create_order_items(self, positions: list[CashboxPosition]) -> List[Dict]:
        order_items = []
        for position in positions:
            if position.marks:
                for item_mark in position.marks:
                    order_items.append(
                        self._create_order_item_with_marks(
                            position, item_mark.mark, item_mark.quantity
                        )
                    )
            else:
                order_items.append(self._create_order_item(position))
        return order_items

    def _get_item_type(self, item: CashboxPosition) -> str:
        """Возвращает значение типа товара."""
        if item.sugar_containing:
            return "product_practical"
        return "product"

    def _base64_encode(self, s: str) -> str:
        base64_bytes = base64.b64encode(s.encode("utf-8"))
        return base64_bytes.decode("utf-8")

    def _create_order_item(self, position: CashboxPosition) -> dict:
        item = {
            "external_id": position.code,
            "type": self._get_item_type(position),
            "name": position.name,
            "price": float(position.price),
            "quantity": float(position.quantity),
            "total": self._calc_total_price(position.quantity, position.price),
            "vat": position.vat,
            "measure": self._get_measure_by_name(position.measure),
            "is_need_mark_code": False,
        }
        return item

    def _create_order_item_with_marks(
        self, position: CashboxPosition, mark: str, quantity: Decimal
    ) -> dict:
        item = {
            "external_id": position.code,
            "type": self._get_item_type(position),
            "name": position.name,
            "price": float(position.price),
            "quantity": float(quantity),
            "total": self._calc_total_price(quantity, position.price),
            "vat": position.vat,
            "measure": self._get_measure_by_name(position.measure),
            "is_need_mark_code": True,
            "mark_code": {"gs1m": self._base64_encode(mark)},
        }
        return item

    def _calc_total_price(self, quantity: Decimal, price: Decimal) -> float:
        total_price = quantity * price
        return float(total_price.quantize(Decimal("0.00"), rounding=PROJECT_ROUNDING))

    def _get_measure_by_name(self, name: str) -> int:
        if not name:
            return MeasureTypes.PIECE
        if name.strip().upper() in ("КГ", "КГ."):
            return MeasureTypes.KILOGRAMM
        if name.strip().upper() in ("Л", "Л."):
            return MeasureTypes.LITER
        return MeasureTypes.PIECE

    def _create_cheque_position(self, position: CashboxPosition) -> Position:
        return Position(
            id=position.code,  # Идентификатор позиции в магазине
            name=position.name,
            price=float(position.price),  # Цена за единицу
            quantity=float(position.quantity),  # Количество единиц
            total=float(position.total),  # Общая стоимость позиции
            # excise=10, # Акциз
            measure=int(MeasureTypes.PIECE),  # Единица измерения
            # user_data='Дополнительный реквизит предмета расчета',
            payment_method=PaymentMethod.PRE_PAYMENT_FULL,  # Метод расчёта
            vat=VatRate.parse(position.vat),  # Тип налога
            payment_object=PaymentObject.PRODUCT,  # Объект расчёта
        )

    @handle_http_exceptions
    def __create_cheque(
        self,
        number: str,
        intent: Intent,
        positions: list,
        payments: list,
        client: CashboxClient,
        company: Optional[CashboxCompany] = None,
    ) -> Any:
        """Создать чек с указанными товарами."""
        check = Check(number, str(intent))
        check.set_company(
            payment_address="shop.samberi.com", tax_system=TaxSystem.COMMON
        )
        check.set_client(email=client.email, phone=client.phone, name=client.name)

        for pos in positions:
            if pos.marks:
                for mark in pos.marks:
                    cash_box_position = CashboxPosition(
                        code=pos.code,
                        name=pos.name,
                        barcode=pos.barcode,
                        measure=pos.measure,
                        vat=pos.vat,
                        price=pos.price,
                        quantity=mark.quantity,
                        sugar_containing=pos.sugar_containing,
                        marks=[],
                    )
                    position: Position = self._create_cheque_position(cash_box_position)
                    position.set_mark_code("gs1m", self._base64_encode(mark.mark))
                    check.add_position(position)
            else:
                check.add_position(self._create_cheque_position(pos))

        total_sum = sum((pos.total for pos in positions))
        check.add_payment(total_sum, PaymentType.CARD)

        task = self.connect.create_task(check, self.query_id)
        return str(task.id)
