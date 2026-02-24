import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, List, Optional

import requests
from django.utils import timezone

from .base import (
    Cashbox,
    CashboxDocument,
    CashboxPosition,
    CashboxChequePayment,
    CashboxClient,
    CashboxCompany,
)
from .exceptions import CashboxException
from .helpers import delete_gs1_symbol

logger = logging.getLogger(__name__)


def handle_http_exceptions(fn: Callable) -> Callable:
    """Декоратор обработки http ошибок при запросе к кассовому сервису."""
    from functools import wraps

    @wraps(fn)
    def wrapper(self: Any, *args: list, **kwargs: dict) -> Any:
        try:
            return fn(self, *args, **kwargs)

        except requests.exceptions.ConnectionError as e:
            logger.error(e)
            raise CashboxException(f"Не удалось подключиться к сервису СетКит. {e}")

        except requests.exceptions.HTTPError as e:
            logger.error(e)
            raise CashboxException(
                f"Неизвестная ошибка при запросе в СетКит. HTTP: {e.response.status_code}. BODY: {e.response.text}"
            )

    return wrapper


class SetkitCashbox(Cashbox):
    """Каркас для работы с СетКит."""

    def __init__(self, url: str, shop: str = "") -> None:
        self.url = url
        self.shop = shop

    @handle_http_exceptions
    def create_document(
        self,
        id: str,
        positions: List[CashboxPosition],
        client: Any = None,
        company: Any = None,
    ) -> CashboxDocument:
        """Создать предварительный чек с указанными товарами."""

        cheque_postitons = self._create_cheque_postitons(positions)

        total_price = sum([item["totalPrice"] for item in cheque_postitons])
        total_price = round(total_price * 100.0) / 100.0

        cheque = {
            "guid": "",
            "shopNumber": self.shop,
            "status": "READY_TO_PAYMENT",
            "dateCreated": int(
                (timezone.now() - datetime(1970, 1, 1)).total_seconds() * 1000
            ),
            "isEditable": True,
            "totalPrice": total_price,
            "discountsValue": 0,
            "positions": cheque_postitons,
        }

        logger.debug(
            f"Запрос создания кассового документа в СетКит: {json.dumps(cheque)}"
        )

        response = requests.post(url=self.url, json=cheque)
        created = response.json()
        if response.status_code == 200:
            cheque["guid"], cheque["status"] = created["guid"], created["status"]
            return CashboxDocument(id=cheque["guid"], type="setkit", data=cheque)
        else:
            logger.error(created)
            message = created["message"] + " " + " ".join(created.get("errors", []))
            raise CashboxException(f"Ошибка создания мягкого чека. {message}")

    @handle_http_exceptions
    def get_document(self, id: str) -> CashboxDocument:
        response = requests.get(url=f"{self.url}/{id}")
        data = response.json()

        if response.status_code == 200:
            return CashboxDocument(id=data["guid"], type="setkit", data=data)

        message = data["message"] + " " + " ".join(data.get("errors", []))
        raise CashboxException(f"Ошибка получения мягкого чека {id}. {message}")

    def get_cheque_by_document_id(self, id: str) -> CashboxDocument:
        return self.get_document(id)

    def _create_cheque_postitons(self, postitons: List[CashboxPosition]) -> List[dict]:
        cheque_postitons = []
        position_order = 0

        for pos in postitons:
            # Маркируемый товар
            if pos.marks:
                for mark_item in pos.marks:
                    cheque_postitons.append(
                        {
                            "positionOrder": position_order,
                            "code": f"{int(pos.code):07}",
                            "name": pos.name,
                            "barcode": pos.barcode,
                            "quantity": float(mark_item.quantity),
                            "unitPrice": float(pos.price),
                            "discountValue": 0,
                            "totalPrice": self._calc_total_price(
                                mark_item.quantity, pos.price
                            ),
                            "isFixedPrice": False,
                            "mark": delete_gs1_symbol(mark_item.mark),
                        }
                    )
                    position_order += 1
                continue

            # Не маркируемый товар
            cheque_postitons.append(
                {
                    "positionOrder": position_order,
                    "code": f"{int(pos.code):07}",
                    "name": pos.name,
                    "barcode": pos.barcode,
                    "quantity": float(pos.quantity),
                    "unitPrice": float(pos.price),
                    "discountValue": 0,
                    "totalPrice": self._calc_total_price(pos.quantity, pos.price),
                    "isFixedPrice": False,
                }
            )
            position_order += 1

        return cheque_postitons

    def _calc_total_price(self, quantity: Decimal, price: Decimal) -> float:
        return round(quantity * price * Decimal("100.0")) / 100.0

    def _create_cheque_position(self, position: CashboxPosition, index: int) -> dict:
        """Преобразование позиции в словарь совместимый с setkit."""
        return {
            "positionOrder": index,
            "code": f"{int(position.code):07}",
            "name": position.name,
            "barcode": position.barcode,
            "quantity": float(position.quantity),
            "marks": [delete_gs1_symbol(item.mark) for item in position.marks],
            "unitPrice": float(position.price),
            "discountValue": 0,
            "totalPrice": round(
                float(position.quantity) * float(position.price) * 100.0
            )
            / 100.0,
            "isFixedPrice": False,  #
        }

    def get_cheque(self, guid: str) -> dict:
        """Получить данные чека по его идентификатору."""
        raise NotImplementedError("Получение чеков не реализовано.")

    def create_sell_return_cheque(
        self,
        id: str,
        positions: List[CashboxPosition],
        payments: List[CashboxChequePayment],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> Any:
        pass

    def update_document(
        self,  # type: ignore[override]
        order_id: str,
        document_id: str,
        position: List[CashboxPosition],
        client: Optional[CashboxClient] = None,
        company: Optional[CashboxCompany] = None,
    ) -> CashboxDocument:
        raise NotImplementedError("Метод не реализован")
