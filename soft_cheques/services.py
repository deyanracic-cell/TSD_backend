from .models import Cheque, Good
from postgres.setRetail10 import SET_RETAIL_10
from common.printing import get_barcode_svg, save_to_pdf, printing_doc
from nevada.settings import SOFT_CHEQUES_PREFIX
from .exceptions import SoftChequeErrors, SoftChequeException

from django.db.models import Sum, F, FloatField

import re
import math


class SoftChequeService(object):
    """сервис для работы с отложенными чеками"""

    SET_RETAIL = SET_RETAIL_10

    @staticmethod
    def create_cheque(wares, user_id=None):
        cheque = Cheque(user_id=user_id)
        cheque.save()
        cheque = Cheque.objects.get(id=cheque.id)
        for ware in wares:
            price = ware.get("price")
            if not price:
                ware_info = SoftChequeService.SET_RETAIL.barcode_info(ware["code"])
                try:
                    price = ware_info["data"][0]["price"]
                except (KeyError, IndexError, TypeError):
                    raise SoftChequeException(
                        SoftChequeErrors.soft_cheques_price_error(
                            "%s - %s" % (ware["code"], ware["name"])
                        )
                    )
            barcode = (
                ware["barcode"][:7]
                if re.match(r"^2[2,3]\d{5,11}", ware["barcode"])
                else ware["barcode"]
            )
            good = Good(
                cheque=cheque,
                product_code=("00000%s" % ware["code"])[-7:],
                product_name=ware["name"],
                barcode=barcode,
                quantity=int(round(float(ware["quantity"]) * 1000.0)),
                price=int(math.ceil(float(price) * 100.0)),
            )
            good.save()
        cheque = Cheque.objects.prefetch_related("good_set").get(id=cheque.id)
        return cheque

    @staticmethod
    def printing(value, printer_name=None):
        cheque = Cheque.objects.get(barcode=value)

        _sum = Good.objects.filter(cheque=cheque).aggregate(
            sum=Sum(
                F("price") / 100.0 * F("quantity") / 1000.0, output_field=FloatField()
            )
        )

        _sum["sum"] = round(_sum["sum"], 2)

        data = dict(
            barcode=get_barcode_svg("%s%s" % (SOFT_CHEQUES_PREFIX, value), width=220),
            text_barcode=value,
            sum="{:0.2f}".format(_sum["sum"]),
            date=cheque.create_date.strftime("%d.%m.%Y"),
        )
        # data.update(_sum)
        pdf_path = save_to_pdf("print_soft_checks.html", data)
        printing_doc(pdf_path, printer_name)
        return True
