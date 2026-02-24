from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import List


@dataclass
class Product:
    code: str
    quantity: Decimal
    amount: Decimal


@dataclass
class SalesPeriod:
    shop: str
    start: datetime
    end: datetime
    products: List[Product]
