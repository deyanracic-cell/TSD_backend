import logging

import requests

from rest_framework import authentication, permissions
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from common.profilers import time_profiler
from nevada.settings import (
    AORDER_ROOT_URL,
    SHOP_NAME,
)
from postgres.soft_cheques import SoftCheques
from service_1c.api_1c import API1CService

from postgres.setRetail10 import SetRetail10 as CashData

logger = logging.getLogger(__name__)


class AuthApiView(APIView):
    authentication_classes = (authentication.TokenAuthentication,)
    # authentication_classes = (BasicAuthentication, SessionAuthentication,)
    permission_classes = (permissions.AllowAny,)
    # permission_classes = (IsAuthenticated,)


class AuthApiViewSet(viewsets.ViewSet):
    # authentication_classes = (BasicAuthentication, SessionAuthentication,)
    authentication_classes = (authentication.TokenAuthentication,)
    # permission_classes = (IsAuthenticated,)
    permission_classes = (permissions.AllowAny,)


class RequestsMixin(object):
    root_url = ""
    httpheaders = {"content-type": "application/json"}

    @time_profiler
    def cget(self, url, params):
        return requests.get(
            self.root_url + url, params=params, headers=self.httpheaders
        )

    @time_profiler
    def cpost(self, url, data):
        t = requests.post(self.root_url + url, data=data, headers=self.httpheaders)
        return t


class AorderApiMixin(RequestsMixin):
    root_url = AORDER_ROOT_URL
    headers = {"content-type": "application/json"}

    @time_profiler
    def cget(self, url, params):
        return requests.get(self.root_url + url, params=params, headers=self.headers)

    @time_profiler
    def cpost(self, url, data):
        return requests.post(self.root_url + url, data=data, headers=self.headers)


class AppSettings(AuthApiView):
    @staticmethod
    def get(request):
        app_settings = {
            "urls": [
                {
                    "url": "/api/check-admin-pswd?value=",
                    "methods": ["GET"],
                    "name": "check_availability",
                    "auth": False,
                    "sync": {"is_sync": False, "method": ""},
                },
                {
                    "url": "/api/systems",
                    "methods": ["GET"],
                    "name": "systems",
                    "auth": True,
                    "sync": {"is_sync": False, "method": ""},
                },
            ]
        }
        return Response(app_settings)


class AorderViewSet(AuthApiViewSet, AorderApiMixin):
    curl = "/getwaresinfo?code={code}&utf8=1"

    def wares_info(self, request):
        barcode = request.query_params["code"]
        r = self.cget(self.curl.format(code=barcode), {})
        result = r.json()
        return Response(result)


class CashInfoViewSet(AuthApiViewSet, CashData):
    # authentication_classes = (TokenUserAuthentication,)
    # permission_classes = (IsAuthenticated,)

    @action(detail=True)
    def get_info(self, request, barcode):
        """Информация по штрихкоду из базы Cash"""
        return Response(self.barcode_info(barcode))

    def ware_info(self, request, barcode):
        info = API1CService.barcode_info(barcode)
        if not info.get("error") and info.get("barcodetype") == "WARES":
            cache_info = self.barcode_info(barcode)["data"][0]
            return Response(
                dict(
                    price=cache_info["price"],
                    code=info["data"]["code"],
                    name=info["data"]["name"],
                    quantity=info["data"]["quantity"],
                    weightbarcode=info["data"]["weightbarcode"],
                    alcohol=info["data"]["alcohol"],
                    ratio=info["data"]["unit"]["ratio"],
                    measure=info["data"]["unit"]["name"],
                    vat=cache_info["vat"],
                )
            )
        else:
            return Response(dict(error=True, code=100, message="Не является товаром"))

    @action(detail=True)
    def current_data_cashier(self, request, warecode):
        return Response(self.get_current_data_cashier(warecode))

    @action(detail=True)
    def sale_today(self, request):
        """Sale today"""
        return Response(self.today())

    @action(detail=True)
    def shops_today(self, request):
        return Response(self.shop_report_today())

    @action(detail=True)
    def cash_summary_today(self, request):
        return Response(self.get_cash_summary_today())


class ShopSet(AuthApiViewSet):
    """docstring for ShopSet."""

    def get_shop_name(self, request):
        name = SHOP_NAME
        # result = {'data': name, 'auth': '2FA'}
        result = {"data": name}
        return Response(result)


class CheckViewSet(AuthApiViewSet, SoftCheques):
    """
    Class for handle check operation for postgrese.
    """

    def create_check(self, request):
        params = {
            # 'barcode': request.data['barcode'],
            "status": request.data["status"],
            "create_date": request.data["createDate"],
            "user_id": request.data["userId"],
        }

        return Response(SoftCheques.create_check(self, params))

    def complete(self, request):
        # params = {"barcode": request.data["barcode"], "status": request.data["status"]}
        data = self.complete()

        return Response(data)

    def get_check_info(self, request):
        check_id = request.query_params["check_id"]
        params = {"check_id": check_id}
        data = self.get_check_request(params)

        return Response(data)

    def change_check(self, request):
        params = {
            "quantity": request.data["quantity"],
            "cheque_id": request.data["cheque_id"],
            "product_code": request.data["product_code"],
        }

        return Response(self.change_check(params))

    def remove_wares(self, request):
        params = {
            "cheque_id": request.data["cheque_id"],
            "product_code": request.data["product_code"],
        }

        return Response(self.remove_wares(params))

    def get_check_list(self, request):
        params = {"user_id": int(request.query_params["userId"])}
        data = SoftCheques.get_check_list(self, params)
        return Response(data)

    def send_wares_to_check(self, request):
        params = {
            "user_id": str(request.data["userId"]),
            "wares_list": request.data["waresList"],
        }

        return Response(SoftCheques.send_wares_to_check(self, params))

    def upload_photo(self, request):
        # photo = request
        return Response("downloaded")


class PrivateTradeMark(AuthApiViewSet):
    def get_trademark_data(self, request):
        # data = self.get_trademark(params)
        data = (
            {
                "name": "First",
                "summa": 525464,
                "summa_plan": 544656,
                "summa_prog": 25,
                "summa_part": 10,
                "customer_part": 54,
                "customer_part_prog": 30,
                "margin": 2220,
                "margin_prog": 10,
                "margin_part": 15,
            },
        )
        return Response({"data": data})
        # return Response(data)

    def get_trademark_list(self, request):
        data = [{"name": "First"}, {"name": "Second"}, {"name": "Third"}]
        return Response({"data": data})


class TestTask(AuthApiViewSet):
    def run_sleep_task(self, request, sleep_time):
        from api.tasks import sleep_task

        sleep_task.delay(int(sleep_time))
        response_data = {
            "error": False,
            "msg": f"Запущен sleep_task({sleep_time})",
            "data": {},
        }
        return Response(response_data)
