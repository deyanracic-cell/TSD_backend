from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Union

from common.helpers import blank_str_field
from decimal import Decimal


class VatType(str, Enum):
    VAT_NO = "no"
    VAT_0 = "0"
    VAT_10 = "10"
    VAT_20 = "20"
    VAT_22 = "22"
    VAT_110 = "110"
    VAT_120 = "120"


@dataclass
class Unit:
    ratio: int
    name: str = blank_str_field()
    main: str = blank_str_field()


@dataclass
class MarkedProductionTypeFrom1C:
    code: Union[str, None] = blank_str_field()
    name: str = blank_str_field()


@dataclass
class WareBarcodeFrom1C:
    unit: str
    mainUnit: bool
    barcode: str = blank_str_field()


@dataclass
class WareFrom1C:
    guid: str
    code: str
    name: str
    waresClass: str
    quantity: int
    weightbarcode: bool
    unit: Unit
    alcohol: bool
    compoundAlcohol: bool
    isMercury: bool
    markedProductionType: MarkedProductionTypeFrom1C
    mpp: Decimal
    plu: int
    images: List[str]

    isDeleted: bool = False
    salesRestriction18: bool = False
    barcodes: List[WareBarcodeFrom1C] = field(default_factory=list)
    sugarContaining: Optional[bool] = False
    vat: Optional[Union[VatType, None]] = None
    segment: str = blank_str_field()
    segmentID: str = blank_str_field()
    producerName: str = blank_str_field()
