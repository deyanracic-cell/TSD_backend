import logging
import datetime
import re
from service_1c.api_1c import API1CService

logger = logging.getLogger(__name__)


class API1CPicking(object):
    """Миксин для модели задач АПИ 1с отборки"""

    ACTIVE_TASK = "order/wares/active"
    CREATE_VIRTUAL_PALLET = "order/pallet/new"
    GET_TRASH_PALLET = "order/pallet/basket"
    CREATE_TASK = "order/wares/create/"
    WARES_OF_PALLETS = "order/wares/"
    CLOSE_TASK = "order/wares/close"
    ADD_WARES_TO_TASK = "order/wares/add"
    MOVE_WARE = "order/wares/move"
    WARES_CHANGE = "pallet/wareschange"
    RM_PALLET = "mp/basket/add"

    @staticmethod
    def get_auth_1c(url, params=None):
        return API1CService.get_auth_1c(url=url, params=params)

    @staticmethod
    def post_auth_1c(url, data={}, params=None):
        return API1CService.post_auth_1c(url, data=data, params=params)

    @staticmethod
    def barcode_info(barcode):
        return API1CService.barcode_info(barcode)

    @staticmethod
    def get_pallets(task_code):
        """Сырые данные из 1с"""
        temp = API1CPicking.get_auth_1c(API1CPicking.WARES_OF_PALLETS + task_code)
        if temp and not temp.get("error"):
            return temp.get("Data")
        return list()

    @staticmethod
    def get_active_task(user_id):
        """
        Получить активную задачу из 1с
        """
        data = API1CPicking.post_auth_1c(
            API1CPicking.ACTIVE_TASK, data=dict(User=user_id, user=user_id)
        )
        if data.get("error") is False:
            return data.get("data")[0]
        return False

    @staticmethod
    def move(wares, task):
        """Перемещает товар"""
        data = dict(
            User=task.user,
            Code=task.task_code,
            data=[dict(wares=ware["code"], get=ware["amount"]) for ware in wares],
        )
        res = API1CPicking.post_auth_1c(API1CPicking.MOVE_WARE, data=data)

        if res and not res.get("error"):
            return True
        return False

    @staticmethod
    def picking_wares(wares_list):
        """
        Отбирает товары которые сущетсвуют в базе 1с
        :wares_list: Распарсенный список товаров
        """
        order_list = []
        for item in wares_list:
            code = item.get("WaresCode") or item.get("Wares")
            data = API1CPicking.barcode_info(code)
            if data:
                order_list.append(item)
        return order_list

    @staticmethod
    def process_raw_data(raw_data):
        """Обрабатывает сырые данные из 1c"""
        if not raw_data:
            return False
        wares = []
        for item in raw_data:
            pallets = item.get("pallets")
            for pallet in pallets:
                if pallet.get("rest") > 0:
                    order = item.get("waresCount") - item.get("waresGet")
                    if order > 0:
                        wares.append(
                            dict(
                                code=item.get("waresCode"),
                                name=item.get("waresName"),
                                pallet_code=str(pallet.get("palletCode")),
                                create_date=datetime.datetime.strptime(
                                    pallet.get("dateCreate"), "%Y-%m-%dT%H:%M:%S"
                                ),
                                total_count=item.get("waresCount"),
                                rest=pallet.get("rest"),
                                get_count=item.get("waresGet"),
                                pallet_barcode=pallet.get("palletBarcode"),
                                site_name=pallet.get("siteCode"),
                                position=pallet.get("rackPosition"),
                                site_barcode=pallet.get("siteBarcode"),
                            )
                        )
        return wares

    @staticmethod
    def parse_code(nomenclature_code):
        if nomenclature_code[:16] == "0" * 16:  # значит это автозаказ
            az = nomenclature_code[17:34]
            wares_list = []
            nomenclature_code = nomenclature_code[35:]
            while nomenclature_code:
                wares_code = re.sub(r"^0*", "", nomenclature_code[:6])
                wares_list.append(
                    dict(
                        Wares=wares_code,
                        wares=wares_code,
                        Count=float(
                            "%s.%s"
                            % (nomenclature_code[7:13], nomenclature_code[14:17])
                        ),
                    )
                )
                nomenclature_code = nomenclature_code[17:]
        return az, wares_list
