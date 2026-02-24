import requests
import math
import logging
from django.utils import timezone
from postgres.setRetail10 import SET_RETAIL_10
from .models import Cheque, Position
from .exceptions import SetKitXException, SetKitXErrors
from mongoengine.base.document import BaseDocument
from common.printing import get_barcode_svg, save_to_pdf, printing_doc
from nevada.settings import SOFT_CHEQUES_PREFIX, SET_KIT_X_URL
import mongoengine


class SetKitXService(object):
    URL = SET_KIT_X_URL
    SET_RETAIL = SET_RETAIL_10

    @staticmethod
    def create_cheque(cheque=None, positions=None):
        if not SetKitXService.URL:
            raise SetKitXException(SetKitXErrors.soft_cheque_config_error)

        if not cheque:
            cheque = Cheque()
        if not cheque.dateCreated:
            cheque.dateCreated = (
                timezone.now() - timezone.datetime(1970, 1, 1)
            ).total_seconds() * 1000
        if not cheque.shopNumber:
            cheque.shopNumber = 1
        if not cheque.isEditable and cheque.isEditable is not False:
            cheque.isEditable = True
        if not cheque.discountsValue:
            cheque.discountsValue = 0
        if not cheque.status:
            cheque.status = Cheque.STATUSES[1]
        cheque.guid = cheque.guid or ""

        SetKitXService._fill_positions(cheque, positions)
        SetKitXService._calc_total_price(cheque)

        logging.getLogger(__name__).debug(cheque.to_json())
        response = requests.post(url=SetKitXService.URL, json=cheque.to_mongo())
        created = response.json()
        if response.status_code == 200:
            cheque.guid = created["guid"]
            cheque.status = created["status"]
            cheque.save()
        else:
            logging.getLogger(__name__).error(created)
            message = created["message"] + " " + " ".join(created.get("errors", []))
            raise SetKitXException(code=created["code"], message=message)
        return cheque

    @staticmethod
    def _fill_positions(cheque: Cheque, positions):
        """
        Заполняет строки чека.
        """
        if positions and len(positions):
            for position in positions:
                if not isinstance(position, BaseDocument):
                    price = None
                    if "price" in position:
                        price = position["price"]
                    if "unitPrice" in position:
                        price = position["unitPrice"]

                    position = Position(
                        code=position["code"],
                        barcode=position["barcode"],
                        quantity=position["quantity"],
                        unitPrice=price,
                        name=position["name"],
                        marks=position.get("marks", []),
                    )
                cheque.positions.append(position)

        for i, pos in enumerate(cheque.positions):
            position = SetKitXService.create_position(pos)
            if not position.positionOrder:
                position.positionOrder = i

    @staticmethod
    def _calc_total_price(cheque: Cheque):
        """
        Рассчитывает итоговую сумму чека.
        """
        total_price = 0
        for pos in cheque.positions:
            if pos.quantity > 0:
                total_price += pos.totalPrice

        if not cheque.totalPrice:
            cheque.totalPrice = round(total_price * 100.0) / 100.0
        else:
            cheque.totalPrice = 0

    @staticmethod
    def create_position(position):
        if not SetKitXService.URL:
            raise SetKitXException(SetKitXErrors.soft_cheque_config_error)
        if not position.unitPrice or not position.code:
            ware_info = None
            if position.barcode:
                ware_info = SetKitXService.SET_RETAIL.barcode_info(position.barcode)
            if (not ware_info or not ware_info["data"]) and position.code:
                ware_info = SetKitXService.SET_RETAIL.barcode_info(position.code)
                if ware_info["data"]:
                    ware_info["data"] = [
                        x for x in ware_info["data"] if x["waresamount"] == 1.0
                    ]
            if not ware_info or not ware_info["data"]:
                raise SetKitXException(SetKitXErrors.no_data(position.name))
            data = ware_info["data"][0]
            position.unitPrice = float(data["price"])
            position.code = data["warescode"]
            if not position.barcode:
                position.barcode = data["barcode"]
            if not position.quantity:
                position.quantity = float(data["waresamount"]) / 1000.0
        if not position.totalPrice:
            position.totalPrice = (
                math.ceil(position.quantity * position.unitPrice * 100.0) / 100.0
            )
        if not position.discountValue:
            position.discountValue = 0
        if not position.isFixedPrice:
            position.isFixedPrice = False
        position.quantity = math.ceil(position.quantity * 1000.0) / 1000.0
        return position

    @staticmethod
    def printing(value, printer_name=None):
        cheque = Cheque.objects.get(guid=value)
        date = timezone.datetime.fromtimestamp(cheque.dateCreated / 1000)
        data = dict(
            barcode=get_barcode_svg("%s%s" % (SOFT_CHEQUES_PREFIX, value), width=220),
            text_barcode=value,
            sum=cheque.totalPrice,
            date=date.strftime("%d.%m.%Y"),
        )
        pdf_path = save_to_pdf("print_soft_checks.html", data)
        printing_doc(pdf_path, printer_name)
        return True

    @staticmethod
    def zpl_printing(cheque):
        if not isinstance(cheque, Cheque):
            try:
                cheque = Cheque.objects.get(guid=cheque)
            except (
                mongoengine.errors.DoesNotExist,
                mongoengine.errors.MultipleObjectsReturned,
            ):
                pass
