import base64
import datetime
import enum
import logging
import re

from decimal import Decimal
from itertools import chain
from typing import Any, ClassVar, Dict, Iterator, List, Optional, Set, Union, Tuple

import mongoengine
import requests

from django.http import Http404
from django.utils import timezone
from mongoengine import DoesNotExist, fields
from simplejson import JSONDecodeError

import common.helpers as helpers

from common.notification.models import Notification, NotificationType
from e_shop.api_1c import API1CESHOP
from e_shop.constants.orders import DEFAULT_TIME_SLOT
from e_shop.exceptions import ErrorMessages, EShopException
from hms_auth.models import HMSUser
from nevada.settings import conf

logger = logging.getLogger(__name__)


class CashboxTypes(str, enum.Enum):
    KOMTET = "komtet"
    SETKIT = "setkit"

    @classmethod
    def choices(cls):
        return tuple((option.name, option.value) for option in cls)


class SiteInfoManager(mongoengine.QuerySet):
    def create_or_update(self, barcode, site):
        site_info = SiteInfo.objects(barcode=barcode).first() or SiteInfo(
            barcode=barcode
        )
        site_info.name = site
        site_info.save()
        return site_info

    def get_or_create_by_barcode(self, barcode, name=""):
        site_info = SiteInfo.objects(barcode=barcode).first()
        if not site_info:
            site_info = SiteInfo(barcode=barcode, name=name)
            site_info.save()
        return site_info


class SegmentQuerySet(mongoengine.QuerySet):
    def get_or_create(self, segment_id: str, name: str) -> "Segment":
        segment = Segment.objects.filter(segment_id=segment_id).first()
        if not segment:
            segment = Segment(segment_id=segment_id, name=name)
            segment.save()

        return segment


class Segment(mongoengine.Document):
    objects: ClassVar[SegmentQuerySet]
    name = mongoengine.StringField()
    segment_id = mongoengine.StringField()

    meta = {
        "strict": False,
        "collection": "eshop_segments",
        "queryset_class": SegmentQuerySet,
        "indexes": ["#id"],
    }


class SiteInfo(mongoengine.Document):
    """Информация о местоположении товара"""

    objects: ClassVar[SiteInfoManager]
    barcode = mongoengine.StringField()
    name = mongoengine.StringField()

    meta = {
        "strict": True,
        "queryset_class": SiteInfoManager,
        "collection": "eshop_site_info",
    }

    def __hash__(self):
        return hash(self.barcode)

    def get_parts(self):
        try:
            _code, _side, _pallet = re.search(
                r"(^[A-ZА-Яа-яёЁ]+-\d+)-(\d+[A-ZА-Я])-(\d+$)",
                self.name,
                flags=re.IGNORECASE,
            ).groups()

        except AttributeError:
            try:
                _code, _side = re.search(
                    r"(^[A-ZА-Яа-яёЁ]+-\d+)-(\d+[A-ZА-Я])",
                    self.name,
                    flags=re.IGNORECASE,
                ).groups()
                _pallet = None
            except AttributeError:
                _code = self.name
                _side = _pallet = None
        return _code, _side, _pallet


class ZoneElement(mongoengine.EmbeddedDocument):
    """Элемент в зоне"""

    name = mongoengine.StringField()
    code = mongoengine.StringField()


class Zone(mongoengine.Document):
    """Разбивка магазина по зонам"""

    objects: ClassVar[mongoengine.QuerySet]

    name = mongoengine.StringField()
    code = mongoengine.StringField()
    priority = mongoengine.IntField(default=0)
    racks = mongoengine.EmbeddedDocumentListField(ZoneElement)
    segments = mongoengine.EmbeddedDocumentListField(ZoneElement)
    segments_obj = mongoengine.ListField(mongoengine.ReferenceField(Segment))

    meta = {"strict": True, "collection": "eshop_zone"}


class MarkedProductionType(mongoengine.EmbeddedDocument):
    """Тип маркируемой продукции."""

    code = mongoengine.StringField()
    name = mongoengine.StringField()


class WareManager(mongoengine.QuerySet):
    def create_or_update(self, **kwargs):
        ware = Ware.objects(code=kwargs["code"]).first() or Ware(code=kwargs["code"])
        for k, v in list(kwargs.items()):
            if hasattr(ware, k):
                setattr(ware, k, v)
        ware.save()
        return ware

    def get_by_code(self, code: str):
        return Ware.objects(code=code).first()


class WareVatTypes(str, enum.Enum):
    VAT_NO = "NO"
    VAT_0 = "0"
    VAT_10 = "10"
    VAT_20 = "20"
    VAT_22 = "22"
    VAT_110 = "110"
    VAT_120 = "120"


class WareUnit(mongoengine.EmbeddedDocument):
    ratio = mongoengine.DecimalField(
        default=Decimal("1.0"), verbose_name="Коэффициент единицы."
    )
    name = mongoengine.StringField(verbose_name="Имя единицы.")
    main = mongoengine.StringField(verbose_name="Имя базовой единицы товара.")


class WareBarcode(mongoengine.EmbeddedDocument):
    barcode = mongoengine.StringField(verbose_name="Штрихкод.")
    unit = mongoengine.StringField(verbose_name="Единица измерения.")
    is_main_unit = mongoengine.BooleanField(
        verbose_name="Признак штрихкода базовой единицы."
    )


class Ware(mongoengine.Document):
    """Товар"""

    objects: ClassVar[WareManager]

    guid = mongoengine.StringField(verbose_name="Идентификатор товара в базе 1С.")
    code = mongoengine.StringField(required=True, unique=True)
    name = mongoengine.StringField()
    measure = mongoengine.StringField()

    balance = mongoengine.IntField()
    site_info = mongoengine.ListField(mongoengine.ReferenceField(SiteInfo))
    picture = mongoengine.StringField()
    balance_site = mongoengine.IntField()
    segment = mongoengine.StringField()
    segment_obj = mongoengine.ReferenceField(Segment)

    marking_type = mongoengine.EmbeddedDocumentField(MarkedProductionType)
    sugar_containing = mongoengine.BooleanField(
        verbose_name="Признак сахаросодержащего товара.", default=False
    )

    wares_class = mongoengine.StringField(
        verbose_name="Тип товара (штучный, весовой и т.п.)", default=""
    )
    weight = mongoengine.BooleanField(
        verbose_name="Признак весового товара.", default=False
    )
    alcohol = mongoengine.BooleanField(
        verbose_name="Признак алкогольного товара.", default=False
    )
    compound_alcohol = mongoengine.BooleanField(
        verbose_name="Признак составного алкоголя.", default=False
    )
    is_mercury = mongoengine.BooleanField(
        verbose_name="Признак товара Меркурия.", default=False
    )
    is_deleted = mongoengine.BooleanField(
        verbose_name="Признак удаления товара.", default=False
    )
    sales_restriction_18 = mongoengine.BooleanField(
        verbose_name="Ограничение продажи 18+.", default=False
    )
    mpp = mongoengine.DecimalField(
        verbose_name="",
        default=Decimal("0.0"),
        max_digits=5,
        decimal_places=3,
        min_value=0.0,
        max_value=99999.0,
    )
    plu = mongoengine.IntField(verbose_name="Номер ПЛУ товара в весах.")
    vat = mongoengine.EnumField(
        WareVatTypes, required=False, default=None, verbose_name="НДС товара."
    )

    unit = mongoengine.EmbeddedDocumentField(
        WareUnit, verbose_name="Базовая единицы товара."
    )
    images = mongoengine.ListField(
        mongoengine.StringField(), verbose_name="Картинки товара."
    )

    barcodes = mongoengine.EmbeddedDocumentListField(
        WareBarcode, verbose_name="Штрихкода товара.", default=[]
    )

    @property
    def near_site(self) -> SiteInfo:
        return sorted(self.site_info, key=lambda x: x.name)[-1]

    def get_zones(self) -> List[Zone]:
        racks = []
        for site in self.site_info:
            code, side, pallet = site.get_parts()
            racks.append(code)
        return Zone.objects(mongoengine.Q(segments__code=self.segment.strip()))

    def get_main_unit_barcode_or_none(self) -> Optional[WareBarcode]:
        """
        Возвращает штришкод базовой единицы, если он существует.

        Returns:
            Optional[WareBarcode]: данные штрихкода базовой единицы или None, если он не задан.
        """
        for barcode in self.barcodes:
            if barcode.is_main_unit:
                return barcode

        return None

    def get_main_unit_barcode_string(self) -> str:
        """
        Возвращает строку штришкода базовой единицы.

        Returns:
            str: штрихкод базовой единицы или пустая строка, если он не задан.
        """
        main_barcode = self.get_main_unit_barcode_or_none()
        barcode_string = main_barcode.barcode if main_barcode is not None else ""
        return barcode_string

    meta = {
        "strict": True,
        "queryset_class": WareManager,
        "collection": "eshop_ware",
        "indexes": [
            "#code",
            "#guid",
        ],
    }

    def __str__(self) -> str:
        return f"«{self.code} - {self.name}»".strip()


class BoxManager(mongoengine.QuerySet):
    def get_or_create(self, barcode: str) -> "Box":
        return Box.objects(barcode=barcode).first() or Box.objects.create(
            barcode=barcode
        )


class Box(mongoengine.Document):
    """Коробка"""

    objects: ClassVar[BoxManager]

    meta = {
        "strict": False,
        "collection": "eshop_box",
        "queryset_class": BoxManager,
        "indexes": [
            "#barcode",
        ],
    }

    barcode = mongoengine.StringField()

    @property
    def order(self):
        return Order.objects(boxes__box=self, _prepared=False).first()


class OrderBox(mongoengine.EmbeddedDocument):
    box = mongoengine.ReferenceField(Box)
    picking = mongoengine.ReferenceField("Picking")

    def get_user_id(self):
        if self.picking is None or not self.picking.user_id:
            return None
        return self.picking.user_id

    def get_user(self):
        if self.picking is None:
            return None
        return self.picking.get_user() if self.picking else None

    def __str__(self):
        return f"box={self.box.barcode}, picking={self.picking.id}"


class WarePickingMark(mongoengine.EmbeddedDocument):
    """Марки товара отборки."""

    mark = mongoengine.StringField()
    mark_type = mongoengine.StringField()
    quantity = mongoengine.DecimalField(precision=3)


class WarePicking(mongoengine.EmbeddedDocument):
    """Набор товара"""

    # Ссылка на отобранный товар (товар из заказа, либо его аналог)
    ware = mongoengine.ReferenceField(Ware, verbose_name="Отобранный товар")
    barcode = mongoengine.StringField(verbose_name="Штрихкод отобранного товара")
    quantity = mongoengine.DecimalField(
        precision=3,
        default=Decimal("0.000"),
        verbose_name="Количество отобранного товара.",
    )
    price = mongoengine.DecimalField(
        default=Decimal("0.00"), required=True, verbose_name="Цена отобранного товара."
    )
    discount_price = mongoengine.DecimalField(
        default=Decimal("0.00"), required=True, verbose_name="Цена с учетом скидки"
    )
    amount = mongoengine.DecimalField(
        default=Decimal("0.00"), required=True, verbose_name="Сумма с учетом скидки"
    )
    bonus_amount = mongoengine.DecimalField(
        default=Decimal("0.00"), required=True, verbose_name="Сумма бонусных баллов"
    )

    site_info = mongoengine.ReferenceField(SiteInfo, null=True, default=None)
    box = mongoengine.ReferenceField(Box)
    marks = mongoengine.EmbeddedDocumentListField(WarePickingMark)

    meta = {"strict": True, "collection": "eshop_ware_picking"}

    @classmethod
    def empty(cls, ware: Ware) -> "WarePicking":
        return cls(
            ware=ware,
            barcode="",
            quantity=Decimal("0.000"),
            price=Decimal("0.00"),
            discount_price=Decimal("0.00"),
            amount=Decimal("0.00"),
            bonus_amount=Decimal("0.00"),
            site_info=Decimal("0.00"),
            marks=[],
        )


class AnalogWare(mongoengine.EmbeddedDocument):
    """Аналог товара"""

    price = mongoengine.DecimalField(default=Decimal("0.0"))
    ware = mongoengine.ReferenceField(Ware)


class OrderWare(mongoengine.EmbeddedDocument):
    """Товар из заказа"""

    NOT_SELECTED = 0
    SELECTED = 1
    NOT_ENOUGH = 2
    NOT_FOUND = 3

    status_choice = (
        (NOT_SELECTED, "НЕ ОТОБРАН"),
        (SELECTED, "ОТОБРАН"),
        (NOT_ENOUGH, "НЕ ХВАТАЕТ"),
        (NOT_FOUND, "ОТСУТСВУЕТ"),
    )

    KINDS = ("PRIMARY", "REPLACEMENT")

    ware = mongoengine.ReferenceField(Ware)
    barcode = mongoengine.StringField()
    # Обязательность
    required = mongoengine.BooleanField(default=False)
    # Сколько нужно отобрать
    quantity = mongoengine.DecimalField(precision=3, default=Decimal("0.000"))
    # Цена
    price = mongoengine.DecimalField(default=Decimal("0.0"))
    # Отборка товара
    ware_pickings = mongoengine.EmbeddedDocumentListField(WarePicking)
    # Замена
    replace = mongoengine.ListField(mongoengine.ReferenceField(Ware))
    replaced = mongoengine.ListField(mongoengine.ReferenceField(Ware))
    analogs = mongoengine.EmbeddedDocumentListField(AnalogWare)

    # Цена с учетом скидок
    discount_price = mongoengine.DecimalField(default=Decimal("0.0"))
    # Сумма с учетом скидок
    amount = mongoengine.DecimalField(default=Decimal("0.0"))
    # Сумма бонусов
    bonus_amount = mongoengine.DecimalField(default=Decimal("0.0"))

    measure = mongoengine.StringField()

    # Сколько отобрано товара.
    order = mongoengine.DecimalField(precision=3, default=Decimal("0.000"))

    status = mongoengine.IntField(choices=status_choice, default=NOT_SELECTED)

    meta = {"strict": False, "collection": "eshop_order_ware"}

    def __hash__(self):
        return hash(self.ware.code)

    def __str__(self):
        return repr(self)

    def __repr__(self):
        return f"OrderWare(id={self.ware.pk}, code={self.ware.code}, name={self.ware.name}, quantity={self.quantity})"

    @property
    def marks(self):
        """Все просканированные марки товара."""
        ware_marks = [picked_ware.marks for picked_ware in self.ware_pickings]
        ware_marks = list(chain.from_iterable(ware_marks))

        return ware_marks

    def get_marks_asdict(self) -> list:
        """Формирует список представления марок товара в виде словаря."""
        return [item.to_mongo().to_dict() for item in self.marks]

    def get_site_info(self):
        si_dict = {site_info.barcode: True for site_info in self.ware.site_info}
        return self.ware.site_info + [
            wp.site_info
            for wp in self.ware_pickings
            if wp.site_info and wp.site_info.barcode not in si_dict
        ]

    def get_segment(self):
        return self.ware.segment

    def update_status(self) -> None:
        """Обновляет статус заказанного товара в зависимости от отобраного количества.

        Если заказанное количество товара равно или превышает необходимое количество,
        то статус товара устанавливается в "SELECTED" (выбран).

        Если заказанное количество товара меньше необходимого количества,
        то статус товара устанавливается в "NOT_ENOUGH" (недостаточно).
        """
        if self.order >= self.quantity:
            self.status = OrderWare.SELECTED
        elif self.order < self.quantity:
            self.status = OrderWare.NOT_ENOUGH

    def get_ware_picking_or_none_by_ware(self, ware: Ware) -> Optional[WarePicking]:
        """
        Выполняет поиск переданного товара (Ware) среди отобранных по текущей позиции,
        если товар есть в отобранном, то возвращается WarePicking, иначе None.
        """
        return self.ware_pickings.filter(ware=ware).first()

    def get_or_create_picking_ware(self, ware: Ware) -> WarePicking:
        """
        Выполняет поиск товара Ware среди отобранных по текущей позиции.
        Если товара нет, то объект отобранного товара создаётся.
        """
        picking_ware = self.get_ware_picking_or_none_by_ware(ware)
        if not picking_ware:
            picking_ware = WarePicking.empty(ware)
            self.ware_pickings.append(picking_ware)
        return picking_ware

    def update_order_sum(self) -> None:
        self.order = sum([item.quantity for item in self.ware_pickings])

    def get_replacement_ware_picking_or_none(self) -> Optional[WarePicking]:
        """Возвращает первый отобранный товар-замену или None, если замен не было."""
        for ware_picking in self.ware_pickings:
            if ware_picking.ware != self.ware:
                return ware_picking
        return None

    def is_valid_replacement(self, replacement_ware: Ware) -> bool:
        # Если нет аналогов, замена возможна на любой товар.
        if not self.analogs:
            return True

        analogs_ware_list = [analog.ware for analog in self.analogs]
        return replacement_ware in analogs_ware_list


class OrderClient(mongoengine.EmbeddedDocument):
    """Данные клиента в заказе."""

    name = mongoengine.StringField()
    email = mongoengine.StringField()
    phone = mongoengine.StringField()
    address = mongoengine.StringField()

    def __str__(self):
        return f"<{self.name}; {self.phone}; {self.email}>"


class OrderChequeManager(mongoengine.QuerySet):
    def get_by_cheque_id_and_type_or_create(
        self, cheque_id: str, type: str
    ) -> "OrderCheque":
        try:
            order_cheque = OrderCheque.objects.get(cheque_id=str(cheque_id), type=type)
        except DoesNotExist:
            order_cheque = OrderCheque(cheque_id=str(cheque_id), type=type)

        return order_cheque

    def filter_by_cheque_day(self, day: datetime.datetime) -> List["OrderCheque"]:
        date_start, date_end = helpers.create_date_range_for_day(day)
        return OrderCheque.objects.filter(date__gte=date_start, date__lte=date_end)


class OrderCheque(mongoengine.Document):
    """Чеки заказа."""

    objects: ClassVar[OrderChequeManager]

    meta = {
        "strict": False,
        "collection": "eshop_cheque",
        "queryset_class": OrderChequeManager,
        "indexes": ["#order_id", "#date"],
    }

    cheque_id = mongoengine.StringField(verbose_name="Номер чека")
    type = mongoengine.StringField(
        choice=CashboxTypes.choices(), verbose_name="Кассовый сервис"
    )
    date = mongoengine.DateTimeField(default=timezone.now, verbose_name="Дата создания")
    order = mongoengine.ReferenceField(
        "Order", verbose_name="Заказ по которому сформирован чек"
    )
    order_number = mongoengine.StringField(default="Номер заказа")
    order_id = mongoengine.StringField(
        verbose_name="Id заказа в базе старого магазина."
    )
    order_return = mongoengine.ReferenceField(
        "OrderReturn", verbose_name="Возврат заказа по котору сформирован чек"
    )
    data = mongoengine.DynamicField(
        verbose_name="Данные чека в формате кассового сервиса"
    )

    def __str__(self):
        return f"(id: {self.pk}, cheque_id: {self.cheque_id})"

    def get_marks(self) -> List[dict]:
        """Извлекает проданные марки из чека.

        Returns:
            List[dict]: список с данными проданных марок (code - код товара, mark - марка товара).
        """
        marks: List[Dict] = []
        if self.type == CashboxTypes.KOMTET:
            positions_with_mark = filter(
                lambda item: item.get("mark_code"), self.data["body"]["positions"]
            )
            positions_with_mark = filter(
                lambda item: item["mark_code"].get("gs1m"), positions_with_mark
            )

            marks = []

            for pos in positions_with_mark:
                mark_base64 = pos["mark_code"]["gs1m"]
                marks.append(
                    {
                        "code": pos["id"],
                        "mark": base64.b64decode(mark_base64).decode("utf-8"),
                    }
                )
        return marks


class OrderCashboxDocument(mongoengine.EmbeddedDocument):
    """
    Данные кассового документа созданного на основании заказа:
    - setkit - это данные мягкого чека созданного через СетКит.
    - komtet - это данные заказа в сервисе комтет.
    """

    id = mongoengine.StringField(verbose_name="Номер документа")
    type = mongoengine.StringField(
        choice=CashboxTypes.choices(), verbose_name="Кассовый сервис"
    )
    date = mongoengine.DateTimeField(default=timezone.now, verbose_name="Дата создания")

    def is_komtet(self):
        return str(self.type).lower() == "komtet"

    def is_setkit(self):
        return str(self.type).lower() == "setkit"


class OrderManager(mongoengine.QuerySet):
    def create_or_update(self, **kwargs: Any) -> "Order":
        order = Order.objects(order_id=kwargs["order_id"]).first() or Order(
            order_id=kwargs["order_id"]
        )
        for k, v in kwargs.items():
            if hasattr(order, k):
                setattr(order, k, v)

        order.save()
        return order

    def get_order(self, **kwargs: str) -> "Order":
        try:
            return Order.objects.get(order_id=kwargs["order_id"])
        except mongoengine.errors.DoesNotExist:
            raise EShopException(code=ErrorMessages.ERROR_NOT_FOUND_ORDER)

    def get_object_or_404(self, pk: str) -> "Order":
        try:
            return Order.objects.get(pk=pk)
        except (DoesNotExist, mongoengine.ValidationError):
            raise Http404(f"Заказ не найден (id={pk}).")

    def is_exists(self, pk: str) -> bool:
        """Проверяет существование заказа с указанным pk."""
        return Order.objects.filter(pk=str(pk)).first() is not None

    def get_by_pk_or_none(self, pk: str) -> Union["Order", None]:
        """Выполняет поиск заказа по pk и возвращает его либо None в случае отсутствия."""
        return Order.objects.filter(pk=str(pk)).first()

    def get_by_order_id_or_none(self, order_id: str) -> Union["Order", None]:
        """Выполняет поиск заказа по order_id и возвращает его либо None в случае отсутствия."""
        return Order.objects.filter(order_id=order_id).first()


class OrderSourceTypes(str, enum.Enum):
    # Интернет-магазин
    SHOP = "SHOP"

    # Интернет-магазин (старый)
    OLDSHOP = "OLDSHOP"

    # Сбермаркет (устаревший тип)
    SBERMARKET = "SBERMARKET"

    # Яндекс еда
    YANDEX_EATS = "yandex_eats"

    # Купер
    KUPER = "kuper"


ORDER_SOURCE_MARKETPLACE: Tuple[OrderSourceTypes, OrderSourceTypes] = (
    OrderSourceTypes.YANDEX_EATS,
    OrderSourceTypes.KUPER,
)


class OrderStatus(str, enum.Enum):
    # Новый заказ (только создан и обрабатывается менеджером)
    NEW = "NEW"

    # По заказу выполнено холдирование средтва.
    PAID = "PAID"

    # Заказ переда в отборку (ожидает отборки)
    PICKING_WAIT = "PICKING_WAIT"

    # Заказ взят в работу (отбирается).
    PICKING = "PICKING"

    # Подготовка заказа к доставке (комплектация), фасовка по пакетам и т.п..
    DELIVERY_PREPARE = "DELIVERY_PREPARE"

    # заказ собран и ожидает доставки.
    DELIVERY_WAIT = "DELIVERY_WAIT"

    # заказ собран и готов к выдаче клиенту.
    ISSUE_WAIT = "ISSUE_WAIT"

    # ошибка обработки отобранного заказа
    DELIVERY_WAIT_ERROR = "DELIVERY_WAIT_ERROR"

    # Заказ отдан в доставку
    DELIVERING = "DELIVERING"

    # Заказ доставлен.
    DELIVERED = "DELIVERED"

    # Заказ отменен
    CANCELED = "CANCELED"

    # Заказ выполнен
    DONE = "DONE"

    @staticmethod
    def get_status_weights() -> Dict["OrderStatus", int]:
        STATUS_WEIGHTS = {
            OrderStatus.NEW: 10,
            OrderStatus.PAID: 20,
            OrderStatus.PICKING_WAIT: 30,
            OrderStatus.PICKING: 40,
            OrderStatus.DELIVERY_PREPARE: 50,
            OrderStatus.DELIVERY_WAIT_ERROR: 55,
            OrderStatus.DELIVERY_WAIT: 60,
            OrderStatus.ISSUE_WAIT: 65,
            OrderStatus.DELIVERING: 70,
            OrderStatus.DELIVERED: 80,
            OrderStatus.DONE: 90,
            OrderStatus.CANCELED: 100,
        }
        return STATUS_WEIGHTS

    def get_status_weight(self) -> int:
        return OrderStatus.get_status_weights()[self]

    def __hash__(self) -> int:
        return hash(self.value)

    def __lt__(self, other: "OrderStatus") -> bool:  # type: ignore[override]
        if isinstance(other, OrderStatus):
            return self.get_status_weight() < other.get_status_weight()
        return NotImplemented

    def __le__(self, other: "OrderStatus") -> bool:  # type: ignore[override]
        if isinstance(other, OrderStatus):
            return self.get_status_weight() <= other.get_status_weight()
        return NotImplemented

    def __gt__(self, other: "OrderStatus") -> bool:  # type: ignore[override]
        if isinstance(other, OrderStatus):
            return self.get_status_weight() > other.get_status_weight()
        return NotImplemented

    def __ge__(self, other: "OrderStatus") -> bool:  # type: ignore[override]
        if isinstance(other, OrderStatus):
            return self.get_status_weight() >= other.get_status_weight()
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, OrderStatus):
            return self.get_status_weight() == other.get_status_weight()
        return NotImplemented


class ReplacementMethods(str, enum.Enum):
    """Способы замены товара"""

    CALL_OTHERWISE_REPLACE = (
        "CALL_OTHERWISE_REPLACE"  # Позвонить. Подобрать замену, если не дозвонились.
    )
    CALL_OTHERWISE_REMOVE = (
        "CALL_OTHERWISE_REMOVE"  # Позвонить. Убрать из заказа, если не дозвонились.
    )
    REPLACE = "REPLACE"  # Не звонить. Подобрать замену.
    REMOVE = "REMOVE"  # Не звонить. Убрать из заказа


class TimeSlot(mongoengine.EmbeddedDocument):
    start = mongoengine.DateTimeField()
    end = mongoengine.DateTimeField()


class Order(mongoengine.Document):
    """Заказ"""

    objects: ClassVar[OrderManager]

    # Идентификатор заказа
    order_id = mongoengine.StringField(required=True)

    # Строковый номер заказа.
    number = mongoengine.StringField(default="")

    # Дата и время создания заказа (загрузки в систему)
    created_at = mongoengine.DateTimeField(required=False)

    # Источник из которого пришел заказ.
    source_type = mongoengine.EnumField(OrderSourceTypes, required=False, default=None)

    # Статус жизненного цикла товара.
    status = mongoengine.EnumField(OrderStatus, required=False, default=None)
    status_error_description = mongoengine.StringField(default="")

    order_wares = mongoengine.EmbeddedDocumentListField(OrderWare)
    # Маршрут
    route_id = mongoengine.IntField()
    # Вес
    weight = mongoengine.DecimalField(default=Decimal("0.0"))
    # Крайний срок
    time_slot = mongoengine.EmbeddedDocumentField(TimeSlot)

    # Способ замены товара
    replacement_method = mongoengine.EnumField(
        ReplacementMethods, required=False, default=None
    )

    _complete = mongoengine.BooleanField(
        default=False
    )  # устанавливается, когда отборка заказа завершена
    _prepared = mongoengine.BooleanField(
        default=False
    )  # устанавливается после комплектации (интерфейс в ТСД), но это не точно
    _assembled = mongoengine.BooleanField(
        default=False
    )  # устанавливается после подтверждения комплектации/сборки заказа

    pause = mongoengine.BooleanField(default=False)

    # Самовывоз из магазина.
    self_delivery = mongoengine.BooleanField(default=False)
    delivery_price = mongoengine.DecimalField(default=Decimal("300.0"))
    service_price = mongoengine.DecimalField(default=Decimal("0.0"))
    url = mongoengine.StringField()
    client = mongoengine.EmbeddedDocumentField(OrderClient)

    editing = mongoengine.BooleanField(default=False)

    issued = mongoengine.BooleanField(default=False)
    issue_user = mongoengine.StringField()
    boxes = mongoengine.EmbeddedDocumentListField(OrderBox)
    cheque = mongoengine.StringField()
    comment = mongoengine.StringField()

    # TODO: использовать для фиксации ключевых изменений.
    _logs = mongoengine.ListField(
        mongoengine.StringField(), verbose_name="Логи жизненного цикла заказа"
    )

    cashbox_doc = mongoengine.EmbeddedDocumentField(OrderCashboxDocument)

    # Тип кассы использованной для создания чека.
    cashbox_type = mongoengine.StringField(choices=("setkit", "komtet"))
    cashbox_cheque = mongoengine.ReferenceField(
        OrderCheque, null=True, verbose_name="Чек созданный по заказу"
    )

    meta = {
        "strict": False,
        "collection": "eshop_order",
        "queryset_class": OrderManager,
        "indexes": [
            "#order_id",
            "#number",
            "time_slot.start",
            "time_slot.end",
        ],
    }

    @staticmethod
    def _create_new_order_notification(order: "Order") -> None:
        """Создание уведомления о появлении нового заказа."""
        notification = Notification(
            type=NotificationType.NEW_ORDER,
            title=f"Новый заказк №{order.number}",
            message=f"Появился новый заказа №{order.number}.",
            payload={"order_pk": order.pk},
        )
        notification.save()

    def save(self, *args: List[Any], **kwargs: Dict[Any, Any]) -> None:  # type: ignore[override]
        created = not self.pk

        if created:
            self.created_at = timezone.now()

        # Устанавливаем номер заказа старого ИМ, т.к. они приходят только с order_id.
        if not self.number and self.order_id:
            self.number = f"IM{self.order_id}"
        super().save(*args, **kwargs)  # type: ignore[arg-type]

        if created:
            Order._create_new_order_notification(self)

    def __str__(self):
        return repr(self)

    def __repr__(self):
        return f"Order(id={self.id}, number={self.number}, order_id={self.order_id})"

    @property
    def assembled(self) -> bool:
        return self._assembled

    @assembled.setter
    def assembled(self, value: bool) -> None:
        self._assembled = value

    @property
    def complete(self):
        return self._complete or self.picked()

    @property
    def prepared(self):
        return self.complete and self._prepared

    @property
    def cheque_barcode(self):
        """Индентификатор заказа/чека в кассовом сервисе: СетКит или Комтет."""
        barcode = ""
        if self.cheque:
            prefix = str(conf.get("soft_cheques", "PREFIX"))
            barcode = f"{prefix}{self.cheque}"

        if self.cashbox_doc:
            barcode = self.cashbox_doc.id
        return barcode

    @property
    def total(self) -> Decimal:
        """
        Вычисляет общую стоимость заказа, умножая количество отобранного товара на его цену и суммируя их.

        Возвращает:
            Decimal: Общая стоимость заказа.
        """
        total = Decimal("0.00")
        for order_ware in self.order_wares:
            total += order_ware.order * order_ware.price
        return round(total, 2)

    def get_boxes_by_picking(self, picking: "Picking") -> List[OrderBox]:
        """Извлекает из заказа все коробки привязанные к указанной отборке."""
        return [
            order_box
            for order_box in self.boxes
            if order_box.picking is not None and order_box.picking.id == picking.pk
        ]

    def picked(self) -> bool:
        r = not [x for x in self.order_wares if x.status == OrderWare.NOT_SELECTED]
        if r:
            self.modify(_complete=True)
        return r

    def get_pickings(self) -> List["Picking"]:
        return [box.picking for box in self.boxes]

    def prepare(self) -> None:
        self.modify(_prepared=True)
        return

    def is_available_for_picking(self) -> bool:
        """
        Проверяет, доступен ли заказ для отборки.

        Returns:
            bool: True, если заказ доступен для отборки, в противном случае False.
        """
        is_available_for_picking_legacy_case = (
            not self.issued and not self._complete and not self._prepared
        )
        is_available_for_picking_eshop_case = (
            self.source_type == OrderSourceTypes.SHOP
            and self.status == OrderStatus.PICKING_WAIT
        )
        is_available_for_picking_marketplace_case = (
            self.source_type in ORDER_SOURCE_MARKETPLACE
            and self.status == OrderStatus.PICKING_WAIT
        )
        return any(
            (
                is_available_for_picking_legacy_case,
                is_available_for_picking_eshop_case,
                is_available_for_picking_marketplace_case,
            )
        )

    def take_box(self, box_barcode, task):
        try:
            box = Box.objects(barcode=box_barcode)[0]
            if not box.order:
                self.update(push__boxes=OrderBox(box=box, picking=task))
            else:
                raise EShopException(message="Коробка привязана к другому заказу")
        except IndexError:
            box = Box(barcode=box_barcode).save()
            self.update(push__boxes=OrderBox(box=box, picking=task))

    def remove_box(self, box_barcode):
        try:
            self.boxes = [b for b in self.boxes if b.box.barcode != box_barcode]
            self.save()
        except IndexError:
            raise EShopException(message="Коробка не привязана к заказу")

    def issue(self, user_id):
        if self.complete:
            self.modify(issued=True, issue_user=str(user_id))
            return True
        else:
            return False

    def empty_cheque(self) -> bool:
        return not self.cheque or self.cheque in [None, "None", "QAZ", "QAZNone"]

    def get_zones(self):
        picking_zones = {}

        def handle_zone(zone, order_ware):
            zone_key = "none"
            if zone:
                zone_key = zone.id
            if zone_key not in picking_zones:
                picking_zones[zone_key] = {
                    "zone": zone,
                    "count": 0,
                    "picked": 0,
                    "absent": 0,
                    "replaced": 0,
                }
            if not order_ware.replaced:
                picking_zones[zone_key]["count"] += 1
                ware = order_ware
                if order_ware["replace"]:
                    picking_zones[zone_key]["replaced"] += 1
                    while ware.replace:
                        try:
                            ware = order_wares[ware.replace[0].id]
                        except KeyError:
                            break
                if ware.status == OrderWare.NOT_FOUND:
                    picking_zones[zone_key]["absent"] += 1
                elif ware.status == OrderWare.SELECTED:
                    picking_zones[zone_key]["picked"] += 1
                elif ware.status == OrderWare.NOT_ENOUGH:
                    picking_zones[zone_key]["picked"] += 1
                    picking_zones[zone_key]["absent"] += 1

        order_wares = {}
        for order_ware in self.order_wares:
            order_wares[order_ware.ware.id] = order_ware
        for order_ware in self.order_wares:
            zones = order_ware.ware.get_zones()
            for zone in zones:
                handle_zone(zone, order_ware)
        return list(picking_zones.values())

    def get_zones_info(self):
        pickings = Picking.objects(orders=self, status__ne="CANCEL")
        zones = self.get_zones()
        for z in zones:
            z["status"] = (
                pickings.filter(zones=z["zone"], status="DONE").first() is not None
            )
        return zones

    def get_wares_info(self):
        info = {
            "count": 0,
            "picked": 0,
            "absent": 0,
            "replaced": 0,
        }
        order_wares = {}
        for order_ware in self.order_wares:
            order_wares[order_ware.ware.id] = order_ware
        for order_ware in self.order_wares:
            if not order_ware.replaced:
                info["count"] += 1
                ware = order_ware
                if order_ware["replace"]:
                    info["replaced"] += 1
                    while ware.replace:
                        try:
                            ware = order_wares[ware.replace[0].id]
                        except KeyError:
                            break
                if ware.status == OrderWare.NOT_FOUND:
                    info["absent"] += 1
                elif ware.status == OrderWare.SELECTED:
                    info["picked"] += 1
                elif ware.status == OrderWare.NOT_ENOUGH:
                    info["picked"] += 1
                    info["absent"] += 1
        return info

    def cashbox_cheque_exists(self):
        """Проверяет наличие ссылки на чек и существование объекта чека (на случай "битой ссылки")."""
        try:
            return self.cashbox_cheque and self.cashbox_cheque.cheque_id
        except (OrderCheque.DoesNotExist, mongoengine.errors.DoesNotExist):
            return False

    def is_ware_present(self, ware: Ware):
        """
        Проверяет, присутствует ли указанный товар в заказе.

        Args:
            ware (Ware): Объект товара, который нужно проверить.

        Returns:
            bool: True, если товар присутствует в заказе, False в противном случае.
        """
        for order_ware in self.order_wares:
            if order_ware.ware == ware:
                return True
        return False

    def find_order_ware(self, ware: Ware) -> OrderWare:
        return self.order_wares.filter(ware=ware).first()

    def get_box_pickings(self) -> List["Picking"]:
        """Список отборок заказа."""
        pickings = set([order_box.picking for order_box in self.boxes])
        return list(pickings)

    def get_active_pickings(self) -> List["Picking"]:
        """Возвращает только активные отборки заказа."""
        return [picking for picking in self.get_box_pickings() if picking.active]

    def get_picked_order_wares(self) -> List[OrderWare]:
        """Возвращает список товаров заказа, которые были отобраны (полностью или частично)."""
        return [order_ware for order_ware in self.order_wares if order_ware.order > 0]

    def find_picker_user(self) -> Optional[HMSUser]:
        latest_picking = (
            Picking.objects.filter(orders=self).order_by("-datetime").first()
        )
        if latest_picking and latest_picking.user_id:
            return HMSUser.objects.filter(UserId=latest_picking.user_id).first()
        return None

    def _add_log(self, msg: str) -> None:
        """Добавляет сообщение в лог объект."""
        current_time = timezone.now().isoformat()
        formatted_msg = f"{current_time} - {msg}"
        self._logs.append(formatted_msg)

    def get_picking_ware(self, ware: Ware) -> WarePicking:
        return next(
            ware_picking
            for order_wares in self.order_wares
            for ware_picking in order_wares.ware_pickings
            if ware_picking.ware == ware
        )

    def is_added_mark(self, mark: str) -> bool:
        """
        Проверяет была ли добавлена указанная марка или нет.

        Args:
            mark: Строка с маркой товара для проверки.

        Returns:
            True если марка уже присутствует в заказе, False в противном случае.
        """
        ware_picking_mark_iterator: Iterator[WarePickingMark] = chain.from_iterable(
            [ow.marks for ow in self.order_wares]
        )
        order_marks: Set[str] = {
            mark_obj.mark for mark_obj in ware_picking_mark_iterator
        }
        return mark in order_marks


class PickingManager(mongoengine.QuerySet):
    def get_task(self, user_id):
        try:
            return Picking.objects.get(user_id=user_id, active=True)
        except mongoengine.errors.DoesNotExist:
            return Picking.objects.create(user_id=user_id)

    def get_object_or_404(self, pk) -> "Picking":
        try:
            return Picking.objects.get(pk=pk)
        except (DoesNotExist, mongoengine.ValidationError):
            raise Http404(f"Отборка не найдена (id={pk}).")

    def get_picking_by_order(self, order: Order) -> "Picking":
        try:
            return Picking.objects.filter(orders__all=[order]).first()
        except (DoesNotExist, mongoengine.ValidationError):
            raise EShopException(f"Не удалось найти отборку по заказу {order}")


class Picking(mongoengine.Document):
    """Отборка товара"""

    objects: ClassVar[PickingManager]

    user_id = mongoengine.IntField(required=True)
    orders = mongoengine.ListField(mongoengine.ReferenceField(Order))
    active = mongoengine.BooleanField(default=True)
    guid_1c = mongoengine.StringField()
    select_guid_1c = mongoengine.StringField()
    zones = mongoengine.ListField(mongoengine.ReferenceField(Zone), ordering="priority")
    status = mongoengine.StringField(default="")
    datetime = mongoengine.DateTimeField(default=timezone.now)

    __e_shop_1c = API1CESHOP

    meta = {
        "strict": False,
        "collection": "eshop_picking",
        "queryset_class": PickingManager,
        "indexes": [
            {
                "fields": ["-datetime"],
            },
        ],
    }

    def __str__(self):
        return f"id={self.id}, user_id={self.user_id}, active={self.active}"

    @property
    def complete(self):
        return not [x for x in self.orders if not x.complete]

    def get_user(self):
        return HMSUser.objects(UserId=self.user_id).first()

    def get_boxes(self):
        boxes = []
        for order in self.orders:
            for order_box in order.boxes:
                if order_box.picking.id == self.id:
                    boxes.append(order_box.box)
        return boxes

    def get_available_zones(self, filter_zones=False):
        # zones = Zone.objects.order_by('priority')
        picking_zones = {}
        for order in self.orders:
            for order_ware in order.order_wares:
                zones = order_ware.ware.get_zones().all()
                for zone in zones:
                    if zone and zone.id not in picking_zones:
                        cond = True
                        if (
                            filter_zones
                            and Picking.objects(
                                pk__ne=self.id, zones=zone, orders__in=self.orders
                            ).first()
                        ):
                            cond = False
                        if cond:
                            try:
                                Picking.objects.get(pk=self.id, zones=zone)
                                picking_zones[zone.id] = {
                                    "taken": True,
                                    "zone": zone,
                                }
                            except (
                                mongoengine.errors.DoesNotExist,
                                mongoengine.errors.MultipleObjectsReturned,
                            ):
                                picking_zones[zone.id] = {
                                    "taken": False,
                                    "zone": zone,
                                }
        return list(picking_zones.values())

    def take_zones(self, zones_id):
        zones = Zone.objects.filter(pk__in=zones_id).order_by("priority")
        self.zones = zones
        self.save()
        return self

    def contains_order(self, order: Order) -> bool:
        """Проверяет наличие заказа в списке заказов отборки."""
        return order in self.orders

    def get_order_by_id(self, order_id) -> Order:
        order = next(filter(lambda item: item.order_id == order_id, self.orders), None)
        if not order:
            raise EShopException(message=f"Заказ {order_id} отсутствует в отборке.")

        return order

    def get_order_ware(self, order: Order, ware_code: str) -> OrderWare:
        ware = next(
            (
                order_ware
                for order_ware in order.order_wares
                if order_ware.ware.code == ware_code
            ),
            None,
        )
        if not ware:
            raise EShopException(
                message=f"В заказе {order.order_id} отсутствует товар {ware_code}"
            )
        return ware

    def get_order_box_by_barcode(self, order: Order, box_barcode: str) -> OrderBox:
        box = next(
            (
                order_box
                for order_box in order.boxes
                if order_box.box.barcode == box_barcode
            ),
            None,
        )
        if not box:
            raise EShopException(
                message=f"Коробка {box_barcode} не привязана к отборке заказа {order.order_id}"
            )

        return box

    def get_ending_orders(self):
        orders = []
        for order in self.orders:
            order_zones_info = order.get_zones_info()
            cond = True
            for order_zone_info in order_zones_info:
                if not order_zone_info["status"] and not len(
                    [z for z in self.zones if z.id == order_zone_info["zone"].id]
                ):
                    cond = False
                    break
            if cond:
                orders.append(order)
        return orders

    def get_only_order_wares(self):
        result = []
        for order in self.orders:
            el = {"order": order, "order_wares": []}
            for order_ware in order.order_wares:
                if (
                    order_ware.status == OrderWare.NOT_SELECTED
                    and not order_ware.replaced
                ):
                    ow_zones = order_ware.ware.get_zones()
                    if len(ow_zones) == 1 and len(
                        [z for z in self.zones if z.id == ow_zones[0].id]
                    ):
                        el["order_wares"].append(order_ware)
            if el["order_wares"]:
                result.append(el)
        return result

    def cancel(self) -> None:
        if not self.active:
            return

        self.modify(active=False, status="CANCEL")

    def start(self):
        self.refresh_wares_data()
        wares = []
        zones = self.get_available_zones()
        if not zones:
            raise EShopException(code=ErrorMessages.ERROR_NO_ZONE)
        for order in self.orders:
            for order_ware in order.order_wares:
                if not order_ware.ware.get_zones().first():
                    raise EShopException(
                        message='Невозможно создать отборку - товар "%s" вне зон'
                        % order_ware.ware.name
                    )
                wares.append(
                    {
                        "code": order_ware.ware.code,
                        "ordered": order_ware.quantity,
                        "numberOrder": order.order_id,
                    }
                )
        res = self.__e_shop_1c.create_task(self.user_id, {"data": wares})
        if not res.get("error") and res.get("guid") and res.get("selectGuid"):
            for order in self.orders:
                for order_box in order.boxes:
                    if not order_box.picking:
                        order_box.picking = self
                order.save()
            self.modify(guid_1c=res.get("guid"), select_guid_1c=res.get("selectGuid"))
        else:
            raise EShopException(message="Не удалось начать задачу")

    def remove_order(self, order_id):
        self.orders = [x for x in self.orders if x.order_id != order_id]
        self.save()

    def get_order(self, url):
        """Получает новый заказ из CRM и 1c"""
        res = requests.get(url, verify=False)

        if res.status_code != 200:
            raise EShopException(code=ErrorMessages.ERROR_GET_ORDER)
        try:
            _order = res.json()
        except JSONDecodeError:
            raise EShopException(code=ErrorMessages.ERROR_GET_ORDER)

        _wares_data = []
        for _ware in _order["products"]:
            _wares_data.append(dict(code=_ware["code"], name=""))
            for _analog in _ware["analogs"]:
                _wares_data.append(dict(code=_analog["code"], name=""))

        _wares = self.__get_wares_info(dict(data=_wares_data))

        wares, order_wares = {}, []

        for _ware in chain(_wares):
            ware = self.add_ware(_ware)
            wares[ware.code] = ware

        for _order_ware in _order["products"]:
            try:
                ware = wares[_order_ware["code"]]
                ware.modify(picture=_order_ware["picture"])
                analogs = [
                    {"price": w["price"], "ware": wares[w["code"]]}
                    for w in _order_ware["analogs"]
                    if wares[w["code"]]
                ]
                order_ware = OrderWare(
                    ware=ware,
                    required=_order_ware["required"],
                    quantity=Decimal(str(_order_ware["quantity"])),
                    measure=_order_ware["measure"],
                    price=Decimal(str(_order_ware["price"])),
                    analogs=analogs,
                )
                order_wares.append(order_ware)
            except KeyError:
                continue

        client = {"name": "", "email": "", "phone": "", "address": ""}
        client.update(_order.get("client", {}))
        client = OrderClient(**client)

        order = Order.objects.create_or_update(
            weight=Decimal(str(_order["weightProd"])),
            time_slot=TimeSlot(
                start=datetime.datetime.strptime(
                    _order["timeslot"]["start"], "%d.%m.%Y %H:%M:%S"
                ),
                end=datetime.datetime.strptime(
                    _order["timeslot"]["start"], "%d.%m.%Y %H:%M:%S"
                )
                + DEFAULT_TIME_SLOT,
            ),
            route_id=_order["way"],
            order_id=_order["id"],
            order_wares=order_wares,
            url=url,
            comment=_order["comment"],
            self_delivery=_order.get("selfDelivery", False),
            client=client,
        )

        self.__add_order(order)
        return order

    def refresh_wares_data(self):
        wares_data = []
        for order in self.orders:
            for order_ware in order.order_wares:
                wares_data.append({"code": order_ware.ware.code})
        try:
            data = API1CESHOP.get_product_info({"data": wares_data})
        except KeyError:
            raise EShopException(code=ErrorMessages.ERROR_GET_PRODUCT_INFO)

        for ware in chain(data):
            self.add_ware(ware)

    def add_ware(self, _ware):
        ware = Ware.objects.create_or_update(
            code=_ware["code"],
            name=_ware["name"],
            balance=_ware["balance"],
            segment=_ware.get("segment"),
            balance_site=_ware.get("balanceSite"),
        )
        if isinstance(_ware.get("site"), (list, tuple)):
            ware.site_info = [
                SiteInfo.objects.create_or_update(
                    barcode=_site["barcode"], site=_site["site"]
                )
                for _site in _ware["site"]
                if _site
            ]
        else:
            if _ware["site"]:
                site_info = SiteInfo.objects.create_or_update(**_ware["site"])
                ware.site_info = [site_info]

        ware.site_info = [w for w in set(ware.site_info)]
        ware.save()
        return ware

    def __add_order(self, order):
        if [x for x in self.orders if order.order_id == x.order_id]:
            raise EShopException(code=ErrorMessages.ERROR_ORDER_EXISTS)
        try:
            self.orders.append(order)
            self.save()
        except mongoengine.errors.DoesNotExist:
            raise EShopException(code=ErrorMessages.ERROR_NOT_FOUND_ORDER)

    def __get_wares_info(self, data):
        try:
            return self.__e_shop_1c.get_product_info(data)
        except KeyError:
            raise EShopException(code=ErrorMessages.ERROR_GET_PRODUCT_INFO)

    def get_status(self, check=True):
        if check or not self.status:
            self.check_status()
        return self.status

    def check_status(self):
        task = API1CESHOP.get_task(self.guid_1c)
        self.status = task["status"]
        if self.status == "PERFORMED":
            self.active = True
        elif self.status == "CANCEL" or self.status == "CLOSE":
            self.active = False
            boxes_barcode = {}
            for box in self.get_boxes():
                boxes_barcode[box.barcode] = True
            for order in self.orders:
                order.boxes = [
                    b for b in order.boxes if b.picking and b.picking.id == self.id
                ]
                for order_ware in order.order_wares:
                    ware_pickings = []
                    for i, picking in order_ware.ware_pickings:
                        if boxes_barcode[picking.box.barcode]:
                            order_ware.order -= picking.quantity
                            if order_ware.order <= 0:
                                order_ware.order = 0
                            order_ware.status = OrderWare.NOT_SELECTED
                        else:
                            ware_pickings.append(picking)
                    order_ware.ware_pickings = ware_pickings
                order.save()
        elif self.status == "DONE":
            self.active = False
        self.save()

    def set_status(self, status, check=False):
        res = self.__e_shop_1c.task_status(
            self.guid_1c, {"userid": self.user_id, "status": status}
        )
        if res.get("error"):
            raise EShopException(
                message=res.get("mes") or "Не удалось изменить статус задачи"
            )
        if check:
            self.check_status()
        else:
            self.modify(status=status)
        return res

    def set_deleted(self):
        self.set_status("CLOSE", True)
        data = self.to_mongo()
        data["orders"] = []
        for order in self.orders:
            o = order.to_mongo()
            for b in order.boxes:
                o["boxes"] = b.box.to_mongo()
                if b.picking.id == self.id:
                    order.update(pull__boxes=b)
            data["orders"].append(o)
        data["zones"] = [z.to_mongo() for z in self.zones]
        deleted = DeletedPicking(datetime=timezone.now(), data=data)
        deleted.save()
        self.delete()

    def is_marketplace(self) -> bool:
        """Проверяет, что эта отборка создана для заказов из маркетплейсов"""
        condition = any(
            order.source_type in ORDER_SOURCE_MARKETPLACE for order in self.orders
        )
        return condition

    def is_new_eshop(self) -> bool:
        return any(order.source_type == OrderSourceTypes.SHOP for order in self.orders)


class DeletedPicking(mongoengine.Document):
    meta = {"strict": False, "collection": "eshop_deleted_picking"}

    datetime = mongoengine.DateTimeField()
    data = mongoengine.DynamicField()


class OrderSoftChequeReturnStatus(enum.Enum):
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    ERROR = "ERROR"
    DONE = "DONE"


class OrderSoftChequeReturnManager(mongoengine.QuerySet):
    def get_by_order_return_id_and_type_or_create(
        self, order_return_id: str, cashbox_type: str
    ) -> "OrderSoftChequeReturn":
        try:
            order_soft_cheque_return = OrderSoftChequeReturn.objects.get(
                order_return_id=order_return_id, cashbox_type=cashbox_type
            )
        except DoesNotExist:
            order_soft_cheque_return = OrderSoftChequeReturn(
                order_return_id=order_return_id, cashbox_type=cashbox_type
            )

        return order_soft_cheque_return

    def get_by_order_id(self, order_id: str) -> "OrderSoftChequeReturn":
        try:
            order_soft_cheque_return = OrderSoftChequeReturn.objects.get(
                order_id=order_id
            )
        except DoesNotExist as exp:
            raise exp

        return order_soft_cheque_return

    def get_by_status(
        self, status: OrderSoftChequeReturnStatus
    ) -> List["OrderSoftChequeReturn"]:
        try:
            order_soft_cheque_return = OrderSoftChequeReturn.objects.filter(
                status=status
            )
            return order_soft_cheque_return
        except DoesNotExist:
            return []


class OrderSoftChequeReturnItemsMark(mongoengine.EmbeddedDocument):
    mark = mongoengine.StringField()
    quantity = mongoengine.DecimalField(precision=3)


class OrderSoftChequeReturnItem(mongoengine.EmbeddedDocument):
    code = mongoengine.StringField()
    name = mongoengine.StringField()
    barcode = mongoengine.StringField()
    measure = mongoengine.StringField()
    vat = mongoengine.StringField()
    price = mongoengine.DecimalField()
    quantity = mongoengine.DecimalField(precision=3)
    sugar_containing = mongoengine.BooleanField()
    marks = fields.EmbeddedDocumentListField(OrderSoftChequeReturnItemsMark)


class OrderSoftChequeReturnPayment(mongoengine.EmbeddedDocument):
    sum = mongoengine.DecimalField()
    payment_type = mongoengine.StringField()


class OrderSoftChequeReturn(mongoengine.Document):
    meta = {
        "strict": False,
        "collection": "eshop_soft_cheque_return",
        "queryset_class": OrderSoftChequeReturnManager,
        "indexes": ["#order_return_id", "#order_id", "#cheque_id"],
    }
    objects: ClassVar[OrderSoftChequeReturnManager]

    cheque_id = mongoengine.StringField()
    cashbox_type = mongoengine.StringField(
        choice=CashboxTypes.choices(), verbose_name="Кассовый сервис"
    )
    date = mongoengine.DateTimeField(default=timezone.now, verbose_name="Дата создания")
    status = mongoengine.EnumField(
        OrderSoftChequeReturnStatus, default=OrderSoftChequeReturnStatus.PROCESSING
    )
    comment = mongoengine.StringField(required=False)
    order_return = mongoengine.ReferenceField(
        "OrderReturn", verbose_name="Возврат заказа по которому сформирован чек"
    )
    order_id = mongoengine.StringField(verbose_name="ID основания возврата")
    order_return_id = mongoengine.StringField(verbose_name="ID возврата")
    items = fields.EmbeddedDocumentListField(OrderSoftChequeReturnItem)
    payment = fields.EmbeddedDocumentField(OrderSoftChequeReturnPayment)


class KafkaErrorMessage(mongoengine.Document):
    """Модель для хранения сообщений из Kafka, при обработке которых возникли ошибки."""

    objects: ClassVar[mongoengine.QuerySet]

    topic = mongoengine.StringField(required=True, verbose_name="Топик Kafka")
    partition = mongoengine.IntField(required=True, verbose_name="Партиция")
    offset = mongoengine.LongField(required=True, verbose_name="Offset")
    key = mongoengine.StringField(verbose_name="Ключ сообщения")
    value = mongoengine.StringField(required=True, verbose_name="Тело сообщения (JSON)")
    error = mongoengine.StringField(required=True, verbose_name="Текст ошибки")
    created_at = mongoengine.DateTimeField(
        required=True, default=timezone.now, verbose_name="Время возникновения ошибки"
    )
    processed = mongoengine.BooleanField(
        default=False, verbose_name="Сообщение повторно обработано"
    )
    processed_at = mongoengine.DateTimeField(verbose_name="Время повторной обработки")

    meta = {
        "collection": "kafka_error_messages",
        "indexes": [
            {"fields": ["topic", "partition", "offset"], "unique": True},
            "key",
            "processed",
            "created_at",
        ],
    }

    def __str__(self):
        return f"KafkaErrorMessage(topic={self.topic}, offset={self.offset}, error={self.error})"
