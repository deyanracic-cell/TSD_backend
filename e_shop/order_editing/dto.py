from dataclasses import dataclass
from decimal import Decimal

from common.helpers import blank_str_field


@dataclass
class EditingWare:
    ware_code: str
    quantity: Decimal
    mark: str = blank_str_field()
    mark_type: str = blank_str_field()
