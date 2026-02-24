import functools

from django.db.models import Sum, F
from django.shortcuts import render

from rest_framework import viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from common.printing import get_barcode_svg, save_to_pdf, printing_doc
from .models import Cheque, Good

# Create your views here.


def assertion_handler(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        try:
            return method(self, request)
        except AssertionError as e:
            return Response({"error": True, "message": e.message})

    return wrapper


class SoftChequesView(viewsets.ViewSet):
    """Отложенные чеки"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    @assertion_handler
    def printing(self, requests):
        value = requests.GET.get("barcode")
        printer_name = requests.GET.get("printer_name", "Datamax-ONeil-E4205A-Mark-III")

        cheque = Cheque.objects.get(barcode=value)

        data = Good.objects.filter(cheque=cheque).aggregate(
            sum=Sum(F("price") / 100.0 * F("quantity") / 1000.0)
        )

        barcode = "QAZ" + value

        data.update(
            dict(
                barcode=get_barcode_svg(barcode, width=250),
                text_barcode=barcode,
                date=cheque.create_date.strftime("%d.%m.%Y"),
            )
        )

        pdf_path = save_to_pdf("print_soft_checks.html", data)

        printing_doc(pdf_path, printer_name)

        if requests.GET.get("fmt") == "html":
            return render(requests, "print_soft_checks.html", data)

        return Response(dict(success=True, error=False))
