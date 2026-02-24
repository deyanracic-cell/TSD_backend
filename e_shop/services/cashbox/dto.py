from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional, TypedDict

from e_shop.models import Ware, Order


@dataclass
class OrderPickingWareMark:
    mark: str
    quantity: Decimal


@dataclass
class PickingWarePriceData:
    quantity: Decimal
    amount: Decimal
    bonus_amount: Decimal
    discount_price: Decimal
    price: Decimal


@dataclass
class OrderPickingWareData(PickingWarePriceData):
    ware: Ware
    ware_code: str
    barcode: str
    measure: Optional[str]
    marks: List[OrderPickingWareMark]


class PickingChequeInfo(TypedDict):
    order: Order
    cheque: str
