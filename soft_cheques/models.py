from typing import ClassVar

from django.db import models

# Create your models here.
from common.zpl_templates import ZPLTemplates, ZPLPrintable
from common import printing
from nevada.settings import SOFT_CHEQUES_PREFIX
from functools import reduce


class Cheque(models.Model, ZPLPrintable):
    barcode: ClassVar[models.CharField] = models.CharField(
        verbose_name="cheque barcode", max_length=255, null=True
    )
    status: ClassVar[models.IntegerField] = models.IntegerField(
        verbose_name="status", default=0
    )
    create_date: ClassVar[models.DateTimeField] = models.DateTimeField(
        verbose_name="create date", null=True, auto_now_add=True
    )
    user_id: ClassVar[models.IntegerField] = models.IntegerField(
        verbose_name="user id", null=True
    )

    class Meta:
        db_table = "cheques_tab"
        managed = False

    def zpl_print(self, printer, port=9100):
        template = ZPLTemplates.soft_cheque_template(
            "%s%s" % (SOFT_CHEQUES_PREFIX, self.barcode), self.get_price()
        )
        printing.print_zpl(printer, template, port=port)

    def get_price(self):
        return reduce(lambda acc, g: acc + g.price, self.good_set, 0)


class Good(models.Model):
    cheque: ClassVar[models.ForeignKey] = models.ForeignKey(
        Cheque, on_delete=models.CASCADE
    )
    product_code: ClassVar[models.CharField] = models.CharField(
        verbose_name="product code", max_length=255, null=True
    )
    product_name: ClassVar[models.CharField] = models.CharField(
        verbose_name="product name", max_length=255, null=True
    )
    barcode: ClassVar[models.CharField] = models.CharField(
        verbose_name="barcode", max_length=255, null=True
    )
    quantity: ClassVar[models.IntegerField] = models.IntegerField(
        verbose_name="ware quantity", default=0
    )
    price: ClassVar[models.IntegerField] = models.IntegerField(
        verbose_name="ware price", default=0
    )

    class Meta:
        db_table = "goods_tab"
        managed = False
