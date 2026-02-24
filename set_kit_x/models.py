import mongoengine

from common import printing
from common.zpl_templates import ZPLTemplates, ZPLPrintable
from nevada.settings import SOFT_CHEQUES_PREFIX


# Create your models here.


class Position(mongoengine.EmbeddedDocument):
    meta = {"strict": False, "collection": "setkitx_position"}

    positionOrder = mongoengine.IntField()
    code = mongoengine.StringField()  # "4810167000258",
    departNumber = mongoengine.IntField()
    barcode = mongoengine.StringField()  # "4810167000258",
    quantity = mongoengine.FloatField()
    marks = mongoengine.ListField(mongoengine.StringField())
    unitPrice = mongoengine.FloatField()
    vat = (mongoengine.FloatField(),)
    vatValue = mongoengine.FloatField()  # 20
    discountValue = mongoengine.FloatField()
    totalPrice = mongoengine.FloatField()
    isFixedPrice = mongoengine.BooleanField()
    name = mongoengine.StringField()
    # isFixedDiscounts: null,
    additionalInfo = mongoengine.StringField()  # "клиент 1. хороший клиент",
    # positionDiscounts: null


class Client(mongoengine.Document):
    meta = {"strict": False, "collection": "setkitx_client"}

    guid = mongoengine.StringField()  # "0001",
    cardNumber = mongoengine.StringField()  # "7000555578975445",
    firstName = mongoengine.StringField()  # "Виталий",
    middleName = mongoengine.StringField()  # Олегович",
    lastName = mongoengine.StringField()  # Denisov",
    email = mongoengine.StringField()  # client1_v@mail.ru",
    phone = mongoengine.StringField()  # "+7-999-111-22-33",
    accumulation = mongoengine.FloatField()  # 25000,
    bonusBalance = mongoengine.FloatField()  # 5000


class Cheque(mongoengine.Document, ZPLPrintable):
    meta = {"strict": False, "collection": "setkitx_cheque"}

    STATUSES = ("CREATED", "READY_TO_PAYMENT", "PAYMENT", "COMPLETED", "CANCELED")

    guid = mongoengine.StringField()  # "ext-01",
    shopNumber = mongoengine.IntField()  # null,
    status = mongoengine.StringField(choices=STATUSES)  # "CREATED",
    dateCreated = mongoengine.IntField()  # 1517481826629,
    isEditable = mongoengine.BooleanField()  # true,
    totalPrice = mongoengine.FloatField()  # 611,
    discountsValue = mongoengine.FloatField()  # 0,
    additionalInfo = mongoengine.StringField()  # "additional information",
    positions = mongoengine.EmbeddedDocumentListField(Position)
    client = mongoengine.ReferenceField(Client)

    @property
    def barcode(self):
        return self.guid

    def zpl_print(self, printer, port=9100):
        template = ZPLTemplates.soft_cheque_template(
            "%s%s" % (SOFT_CHEQUES_PREFIX, self.guid), self.totalPrice
        )
        printing.print_zpl(printer, template, port=port)
