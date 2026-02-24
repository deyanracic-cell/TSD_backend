import time

import requests
from simplejson import JSONDecodeError

from common.api1c.utils import (
    encode_barcode_to_base64_for_1c,
    is_barcode_need_encode_in_base64,
)
from service_1c.api_1c import API1CService


class API1CESHOP(object):
    """АПИ 1с для интернет магазина"""

    PRODUCT_BALANCE = "product/balance"
    TASK = "/docs/task/"
    WRITE_OFF = "/docs/write_off/"
    TASKSELECT = "/docs/ishopselect/"
    ESHOPORDERS = (
        "https://shop.samberi.com/local/ajax/samberi_orders_after_timestamp.php"
    )
    ESHOP_ODER_DETAIL = "https://shop.samberi.com/local/ajax/samberi_order_detail.php"

    @staticmethod
    def get_product_info(data):
        """Получить информацию о товаре"""

        res = API1CService.post_auth_1c(API1CESHOP.PRODUCT_BALANCE, data=data)
        assert res, "No data %s" % API1CESHOP.PRODUCT_BALANCE
        return res["data"]

    @staticmethod
    def create_task(user_id, wares):
        """Создать задание вида ISHOPSELECT"""

        wares["userId"] = user_id
        wares["type"] = "onlineSelection"
        res = API1CService.post_auth_1c(API1CESHOP.TASK, data=wares)
        assert res, "No data %s" % API1CESHOP.TASK
        return res

    @staticmethod
    def task_status(guid, data):
        """Изменить статус задания"""

        res = API1CService.put_auth_1c("%s%s" % (API1CESHOP.TASK, guid), data=data)
        assert res, "No data %s" % API1CESHOP.TASK
        return res

    @staticmethod
    def get_task_status(guid):
        """Изменить статус задания"""

        res = API1CService.get_auth_1c("%s%s" % (API1CESHOP.TASK, guid))
        assert res, "No data %s" % API1CESHOP.TASK
        return res

    @staticmethod
    def get_task(guid):
        """Получить информацию по заданию сотрудника"""

        res = API1CService.get_auth_1c("%s%s" % (API1CESHOP.TASK, guid))
        assert res, "No data %s" % API1CESHOP.TASK
        return res

    @staticmethod
    def get_taskselect(guid):
        """Получить инфо по заданию на отборку"""

        res = API1CService.get_auth_1c("%s%s" % (API1CESHOP.TASKSELECT, guid))
        assert res["data"], "No data %s" % API1CESHOP.TASKSELECT
        return res["data"]

    @staticmethod
    def post_taskselect(guid, data):
        """Отправить инфо по заданию на отборку"""

        res = API1CService.put_auth_1c(
            "%s%s" % (API1CESHOP.TASKSELECT, guid), data={"data": data}
        )
        assert res, "No data %s" % API1CESHOP.TASKSELECT
        return res

    @staticmethod
    def get_eshop_orders():
        """Получить заказы интернет-магазина"""

        res = requests.post(
            API1CESHOP.ESHOPORDERS, data={"timestamp": str(int(time.time()))}
        )
        assert res.status_code == 200, "Wrong answer %s" % API1CESHOP.ESHOPORDERS
        try:
            return res.json()
        except JSONDecodeError:
            return {}

    @staticmethod
    def get_eshop_order(order_id: int) -> dict:
        res = requests.get(API1CESHOP.ESHOP_ODER_DETAIL, params={"id": order_id})
        try:
            return res.json()
        except JSONDecodeError:
            return {}

    @staticmethod
    def get_barcodeinfo(barcode: str) -> dict:
        """Получить данные по штрихкоду (товара, палеты, места и т.д.)

        Args:
            barcode (str): строка штрихкода

        Returns:
            dict: данные которые возвращены АПИ ХМС 1С.
        """
        params = {}

        if is_barcode_need_encode_in_base64(barcode):
            params["type"] = "base64"
            barcode = encode_barcode_to_base64_for_1c(barcode)

        info = API1CService.get_auth_1c(
            API1CService.BARCODE_INFO + barcode, params=params
        )
        if info and not info.get("error"):
            return info
        return dict()

    @staticmethod
    def write_off_create(order_write_off):
        """Создать акт списания"""

        data = order_write_off.get_1s_data()
        res = API1CService.post_auth_1c(API1CESHOP.WRITE_OFF, data=data)
        assert res, "No data %s" % API1CESHOP.WRITE_OFF
        return res
