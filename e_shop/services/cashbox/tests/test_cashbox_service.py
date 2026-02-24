from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional

import pytest

from common.cashbox.base import (
    Cashbox,
    CashboxCompany,
    CashboxDocument,
    CashboxPosition,
)
from e_shop.exceptions import EShopException
from e_shop.models import OrderCashboxDocument, Ware
from e_shop.services.cashbox.dto import OrderPickingWareData, PickingWarePriceData
from e_shop.services.cashbox.service import CashboxService, calc_price_with_bonuses


@dataclass
class DummyOrder:
    number: str
    cashbox_doc: Optional[OrderCashboxDocument] = None

    def modify(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class DummyCashbox(Cashbox):
    def __init__(self) -> None:
        self.created = False
        self.updated = False
        self.last_update_document_id: Optional[str] = None

    def create_document(
        self,
        id: str,
        positions: List[CashboxPosition],
        client=None,
        company=None,
    ) -> CashboxDocument:
        self.created = True
        return CashboxDocument(id="doc-create", type="setkit", data={"id": id})

    def update_document(
        self,
        order_id: str,
        document_id: str,
        position: List[CashboxPosition],
        client=None,
        company=None,
    ) -> CashboxDocument:
        self.updated = True
        self.last_update_document_id = document_id
        return CashboxDocument(id="doc-update", type="setkit", data={"id": order_id})

    def get_document(self, id: str) -> dict:
        return {}

    def get_cheque_by_document_id(self, id: str) -> CashboxDocument:
        return CashboxDocument(id=id, type="setkit", data={})

    def create_sell_return_cheque(self, id: str, positions, payments, client, company):
        return None


def _cashbox_company() -> CashboxCompany:
    return CashboxCompany(
        name="Test LLC",
        payment_address="https://example.com",
        place_address="Test address",
        inn="0000000000",
    )


@pytest.mark.parametrize("payload_kind", ["picking", "order"])
@pytest.mark.parametrize(
    ("bonus_amount", "discount_price", "expected"),
    [
        (Decimal("4"), Decimal("7"), 8.0),
        (Decimal("0"), Decimal("7"), 7.0),
        (Decimal("0"), Decimal("0"), 10.0),
    ],
)
def test_calc_price_with_bonuses(payload_kind, bonus_amount, discount_price, expected):
    payload_values = {
        "quantity": Decimal("2"),
        "amount": Decimal("20"),
        "bonus_amount": bonus_amount,
        "discount_price": discount_price,
        "price": Decimal("10"),
    }

    if payload_kind == "picking":
        payload = PickingWarePriceData(**payload_values)
    else:
        payload = OrderPickingWareData(
            ware=Ware(),
            ware_code="1",
            quantity=payload_values["quantity"],
            price=payload_values["price"],
            discount_price=payload_values["discount_price"],
            barcode="",
            measure=None,
            amount=payload_values["amount"],
            bonus_amount=payload_values["bonus_amount"],
            marks=[],
        )

    result = calc_price_with_bonuses(payload)
    assert float(result) == pytest.approx(expected)


def test_get_order_cashbox_type_raises_for_unknown_source():
    order = type("OrderStub", (), {"source_type": "UNKNOWN"})()
    with pytest.raises(EShopException):
        CashboxService.get_order_cashbox_type(order)


def test_create_order_cheque_calls_create_document(monkeypatch):
    service = CashboxService()
    dummy_cashbox = DummyCashbox()

    monkeypatch.setattr(service, "get_cashbox_service", lambda _order: dummy_cashbox)
    monkeypatch.setattr(service, "get_cashbox_positions_from_order", lambda _order: [])
    monkeypatch.setattr(service, "get_cashbox_company_from_settings", _cashbox_company)
    monkeypatch.setattr(service, "get_order_cashbox_type", lambda _order: "setkit")

    order = DummyOrder(number="123")
    result = service.create_order_cheque(order)

    assert dummy_cashbox.created is True
    assert dummy_cashbox.updated is False
    assert result == "doc-create"
    assert order.cashbox_doc.id == "doc-create"


def test_update_order_cheque_calls_update_document(monkeypatch):
    service = CashboxService()
    dummy_cashbox = DummyCashbox()

    monkeypatch.setattr(service, "get_cashbox_service", lambda _order: dummy_cashbox)
    monkeypatch.setattr(service, "get_cashbox_positions_from_order", lambda _order: [])
    monkeypatch.setattr(service, "get_cashbox_company_from_settings", _cashbox_company)
    monkeypatch.setattr(service, "get_order_cashbox_type", lambda _order: "setkit")

    order = DummyOrder(
        number="123",
        cashbox_doc=OrderCashboxDocument(type="setkit", id="existing"),
    )
    result = service.update_order_cheque(order)

    assert dummy_cashbox.created is False
    assert dummy_cashbox.updated is True
    assert dummy_cashbox.last_update_document_id == "existing"
    assert result == "doc-update"
