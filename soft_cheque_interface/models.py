from django.utils import timezone

import mongoengine
from mongoengine.errors import DoesNotExist
import re

from .services import SCIService
from .exceptions import SCIException, SCIErrors
from common.helpers import get_ean_barcode
from nevada.settings import SOFT_CHEQUES_TYPE

# Create your models here.


class UserManager(mongoengine.QuerySet):
    def create_or_update(self, *args, **kwargs):
        user = User.objects(user_id=kwargs["user_id"]).first() or User(
            user_id=kwargs["user_id"]
        )
        for k, v in list(kwargs.items()):
            if hasattr(user, k):
                setattr(user, k, v)
        user.save()
        return user

    def get_by_barcode(self, barcode):
        user_data = SCIService.get_user(barcode)
        user_data = user_data[0]
        user = User.objects.create_or_update(
            barcode=barcode,
            user_id=user_data["UserId"],
            user_fio=user_data["UserFIO"],
            user_name=user_data["UserName"],
        )
        return user


class User(mongoengine.Document):
    """Пользователи"""

    user_id = mongoengine.IntField(unique=True, required=True)
    barcode = mongoengine.StringField()
    user_name = mongoengine.StringField()
    user_fio = mongoengine.StringField()

    meta = {"strict": False, "collection": "sci_user", "queryset_class": UserManager}


class UnitManager(mongoengine.QuerySet):
    def get_or_create(self, *args, **kwargs):
        unit = Unit.objects(name=kwargs.get("name"), ratio=kwargs.get("ratio")).first()
        if not unit:
            unit = Unit(*args, **kwargs)
            unit.save()
        return unit


class Unit(mongoengine.Document):
    """Единица измерения товара"""

    name = mongoengine.StringField(required=True)
    main = mongoengine.StringField()
    ratio = mongoengine.FloatField(required=True)

    meta = {
        "strict": False,
        "indexes": [{"fields": ("name", "ratio"), "unique": True}],
        "collection": "sci_unit",
        "queryset_class": UnitManager,
    }

    @property
    def unit_name(self):
        return "%s %s" % (self.ratio, self.name)

    def delete(self, *args, **kwargs):
        if Interface.objects(wares__unit=self).count():
            raise SCIException(SCIErrors.delete_error(self.unit_name))
        return super(Unit, self).delete(*args, **kwargs)


class WareManager(mongoengine.QuerySet):
    def create_or_update(self, **kwargs):
        ware = Ware.objects(code=kwargs["code"]).first() or Ware(code=kwargs["code"])
        for k, v in list(kwargs.items()):
            if hasattr(ware, k):
                setattr(ware, k, v)
        ware.save()
        return ware

    def create_by_code(self, code):
        info = SCIService.SET_RETAIL.barcode_info(code)
        if not info["data"] or not len(info["data"]):
            raise SCIException(SCIErrors.no_ware)
        else:
            data = info["data"][0]
        barcodeinfo = SCIService.get_barcodeinfo(code)
        if barcodeinfo.get("error") or not barcodeinfo["barcodetype"] == "WARES":
            raise SCIException(message=barcodeinfo["mes"], code=-1)
        # if barcodeinfo['data']['weightbarcode'] and not barcodeinfo['data'].get('deliveryUnit'):
        #     raise SCIException(SCIErrors.no_delivery_unit)
        unitData = (
            barcodeinfo["data"]["deliveryUnit"]
            if barcodeinfo["data"]["weightbarcode"]
            and barcodeinfo["data"].get("deliveryUnit")
            else barcodeinfo["data"]["unit"]
        )
        unit = Unit.objects.get_or_create(
            name=unitData["name"], ratio=float(unitData["ratio"])
        )
        ware = Ware.objects.create_or_update(
            code=data["warescode"],
            barcode=data["barcode"],
            name=data["waresname"],
            price=float(data["price"]),
        )
        return ware, unit


class Ware(mongoengine.Document):
    """Товар для набора в чек"""

    meta = {"strict": False, "collection": "sci_ware", "queryset_class": WareManager}

    code = mongoengine.StringField(unique=True, required=True)
    barcode = mongoengine.StringField()
    name = mongoengine.StringField()
    price = mongoengine.FloatField(default=0)

    @property
    def weight_barcode(self):
        return re.match(r"^2[2,3]\d{5,11}$", self.barcode)

    def update_price(self):
        info = SCIService.SET_RETAIL.barcode_info(self.code)
        if not info["data"] or not len(info["data"]):
            raise SCIException(SCIErrors.no_ware)
        else:
            data = info["data"][0]
        self.modify(price=float(data["price"]))


class InterfaceWare(mongoengine.EmbeddedDocument):
    """Товар в интерфейсе"""

    INACTIVE = 0
    ACTIVE = 1

    status_choice = (
        (INACTIVE, "Не активен"),
        (ACTIVE, "Активен"),
    )

    ware = mongoengine.ReferenceField(Ware)
    unit = mongoengine.ReferenceField(Unit)
    status = mongoengine.IntField(default=ACTIVE)


class Interface(mongoengine.Document):
    """Интерфейс для создания чеков"""

    meta = {"strict": False, "collection": "sci_interface"}

    name = mongoengine.StringField(unique=True, required=True)
    wares = mongoengine.EmbeddedDocumentListField(InterfaceWare)
    users = mongoengine.ListField(mongoengine.ReferenceField(User, unique=True))

    def update_prices(self):
        for interface_ware in self.wares:
            interface_ware.ware.update_price()

    def add_ware(self, code):
        ware, unit = Ware.objects.create_by_code(code)
        if self.wares.filter(ware=ware).count():
            raise SCIException(SCIErrors.already_exists("товар в интерфейсе"))
        interface_ware = InterfaceWare(ware=ware, unit=unit)
        self.modify(push__wares=interface_ware)
        return interface_ware

    def remove_ware(self, code):
        info = SCIService.SET_RETAIL.barcode_info(code)
        if not info["data"] or not len(info["data"]):
            raise SCIException(SCIErrors.no_ware)
        else:
            data = info["data"][0]
        ware = Ware.objects(code=data["warescode"]).first()
        try:
            interface_ware = self.wares.filter(ware=ware)[0]
        except IndexError:
            raise SCIException(SCIErrors.absent("товар в интрефейсе"))
        self.modify(pull__wares=interface_ware)
        return True

    def change_ware_unit(self, code, unit_ratio=None, unit_id=None):
        try:
            interface_ware = [x for x in self.wares if x.ware.code == code][0]
        except IndexError:
            raise SCIException(SCIErrors.absent("товар в интерфейсе"))
        if unit_id:
            try:
                unit = Unit.objects.get(pk=unit_id)
            except DoesNotExist:
                raise SCIException(SCIErrors.absent("интерфейс"))
        else:
            unit = Unit.objects.get_or_create(
                name=interface_ware.unit.name, ratio=unit_ratio
            )
        interface_ware.unit = unit
        interface_ware.save()
        return unit

    def add_user(self, barcode):
        user = User.objects.get_by_barcode(barcode)
        if len([x for x in self.users if x == user]):
            raise SCIException(SCIErrors.already_exists("Доступ у пользователя"))
        self.modify(push__users=user)
        return user

    def remove_user(self, barcode):
        try:
            user = User.objects.get(barcode=barcode)
        except DoesNotExist:
            raise SCIException(SCIErrors.no_data("пользователь"))
        if len(self.users) > 1:
            self.modify(pull__users=user)
        else:
            raise SCIException(SCIErrors.delete_error(user.user_name))


class SoftChequeWare(mongoengine.EmbeddedDocument):
    ware = mongoengine.ReferenceField(Ware)
    quantity = mongoengine.FloatField()
    # price = mongoengine.FloatField()

    @property
    def ean_barcode(self):
        return (
            get_ean_barcode(self.ware.barcode, self.quantity)
            if self.ware.weight_barcode
            else self.ware.barcode
        )


class SoftCheque(mongoengine.Document):
    """Лог мягких чеков"""

    meta = {"strict": False, "collection": "sci_soft_cheque"}

    interface = mongoengine.ReferenceField(Interface)
    wares = mongoengine.EmbeddedDocumentListField(SoftChequeWare)
    date = mongoengine.DateTimeField(default=timezone.now())
    cheque = mongoengine.StringField()

    def create_soft_cheque(self, user):
        wares = []
        for w in self.wares:
            ware_info = SCIService.SET_RETAIL.barcode_info(w.ware.code)
            try:
                price = float(ware_info["data"][0]["price"])
                w.ware.price = price
                w.ware.save()
            except (KeyError, IndexError, TypeError):
                price = w.ware.price
            wares.append(
                {
                    "code": w.ware.code,
                    "name": w.ware.name,
                    "quantity": w.quantity,
                    "barcode": w.ean_barcode,
                    "unitPrice": price,
                    "price": price,
                }
            )
        if SOFT_CHEQUES_TYPE == "soft_cheques":
            cheque = SCIService.SOFT_CHEQUE.create_cheque(wares, user.user_id)
        else:
            cheque = SCIService.SET_KIT_X.create_cheque(positions=wares)
        if not cheque:
            raise SCIException(SCIErrors.soft_cheques_create)
        self.cheque = cheque.barcode
        self.save()
        return cheque

    def print_cheque(self):
        if SOFT_CHEQUES_TYPE == "soft_cheques":
            return self.cheque and SCIService.SOFT_CHEQUE.printing(self.cheque)
        else:
            return self.cheque and SCIService.SET_KIT_X.printing(self.cheque)
