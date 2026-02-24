# -*- coding: utf-8 -*-

import datetime
from itertools import chain
from typing import Dict, List, Any

import simplejson as json

import requests

from decimal import Decimal

from django.core.management.base import BaseCommand
from e_shop.api_1c import API1CESHOP
from e_shop.constants.orders import DEFAULT_TIME_SLOT
from nevada.settings import ORDERS_URL

from multiprocessing.dummy import Pool as ThreadPool

from e_shop.models import Order, OrderWare, Ware, SiteInfo, TimeSlot


class ParseError(Exception):
    pass


# TODO: неиспользуемая команда для manage.py?
class Command(BaseCommand):
    help = """
            Получает заказы
           """
    errors: List[Dict[str, Any]] = []

    __e_shop_1c = API1CESHOP

    def handle(self, *args, **options):
        url = ORDERS_URL
        pool = ThreadPool(processes=3)
        res = requests.get(url, verify=False)

        if res.status_code != 200:
            print("Error get urls for bitrix crm")
            exit()

        _orders = pool.map(self.open_url, res.json())
        pool.close()
        pool.join()

        _wares_code = []
        for _order in chain(_orders):
            codes = [ware["code"] for ware in _order["products"]]
            _wares_code.extend(codes)

        _wares_data = [dict(code=_code, name="") for _code in set(_wares_code)]

        _wares = self.get_wares_info(dict(data=_wares_data))
        wares = {}
        for _ware in chain(_wares):
            ware = Ware.objects.create_or_update(
                code=_ware["code"], name=_ware["name"], balance=_ware["balance"]
            )
            if isinstance(_ware["site"], (list, tuple)):
                site_info = [
                    SiteInfo.objects.create_or_update(**_site)
                    for _site in _ware["site"]
                    if _site
                ]
                ware.site_info.extend(site_info)
            else:
                if _ware["site"]:
                    site_info = SiteInfo.objects.create_or_update(**_ware["site"])
                    ware.site_info.append(site_info)

            ware.site_info = [w for w in set(ware.site_info)]
            ware.save()
            wares[ware.code] = ware

        ord_count = 0

        for _order in _orders:
            order_wares = []
            for _order_ware in _order["products"]:
                try:
                    ware = wares[_order_ware["code"]]
                    order_ware = OrderWare(
                        ware=ware,
                        required=_order_ware["required"],
                        quantity=Decimal(str(_order_ware["quantity"])),
                    )
                    order_wares.append(order_ware)
                except KeyError:
                    continue
            Order.objects.create_or_update(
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
            )
            ord_count += 1

        print("Добавлено заказов %d" % ord_count)

    def get_wares_info(self, data):
        try:
            return self.__e_shop_1c.get_product_info(data)
        except KeyError:
            self.errors.append(
                dict(
                    error=True,
                    url=self.__e_shop_1c.PRODUCT_BALANCE,
                    body=json.dumps(data),
                )
            )

    def open_url(self, url):
        res = requests.get(url, verify=False)
        if res.status_code == 200:
            return res.json()
        else:
            self.errors.append(dict(error=True, url=url, status=res.status_code))
