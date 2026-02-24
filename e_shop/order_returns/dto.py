from dataclasses import dataclass
from typing import Optional


@dataclass
class OrderReturnSoftChequeProcessing:
    id: str
    order_id: str
    order_number: str
    is_error: bool
    external_code: Optional[str] = None
    description: Optional[str] = None
