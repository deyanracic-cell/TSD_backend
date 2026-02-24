import datetime
from copy import copy
from typing import List

import mongoengine

# from service_1c.models import RequestAuth
from decimal import Decimal

from picking_goods.api_1c import API1CPicking
from picking_goods.exceptions import ErrorPickingTask, MessagesError
from service_1c.models import Document1c
from functools import reduce


class OrderWare(mongoengine.Document):
    """Отобранные товары"""

    task_code = mongoengine.StringField()
    virtual_pallet_barcode = mongoengine.StringField()
    code = mongoengine.StringField(required=True)
    name = mongoengine.StringField()
    # Отобранно
    get_count = mongoengine.DecimalField(default=Decimal("0.0"))
    # Сколько нужно отобрать
    total_count = mongoengine.DecimalField(default=Decimal("0.0"))
    # С каких паллет уже собрали
    pallets = mongoengine.ListField(mongoengine.ReferenceField("Pallet"))
    # На каких паллетах не хватает для отборки
    not_enough_pallets = mongoengine.ListField(mongoengine.ReferenceField("Pallet"))

    meta = {"strict": False, "collection": "picking_goods_order_ware"}

    @property
    def order(self):
        return self.total_count - self.get_count


class Ware(mongoengine.Document):
    """Товар"""

    task_code = mongoengine.StringField()
    code = mongoengine.StringField(required=True)
    name = mongoengine.StringField()
    create_date = mongoengine.DateTimeField()
    # Количество товара на паллете
    rest = mongoengine.DecimalField(default=Decimal("0.0"))
    # Сколько нужно отобрать
    total_count = mongoengine.DecimalField(default=Decimal("0.0"))
    # Сколько отобранно
    get_count = mongoengine.DecimalField(default=Decimal("0.0"))
    not_enough = mongoengine.BooleanField(default=False)  # Не хватает на паллете

    meta = {"strict": False, "collection": "picking_goods_ware"}

    @property
    def order(self):
        return self.total_count - self.get_count


class VirtualPallet(mongoengine.Document):
    """Виртуальная паллета"""

    code = mongoengine.StringField()
    barcode = mongoengine.StringField()
    order_wares = mongoengine.ListField(mongoengine.ReferenceField(OrderWare))
    meta = {"strict": False, "collection": "picking_goods_virtual_pallet"}

    def __hash__(self):
        return hash(self.code)


class VirtualPallets(object):
    """Обертка для виртуальных паллет"""

    def __init__(self, pallets=[]):
        self.pallets = pallets
        self.index = 0

    def __iter__(self):
        return self

    def __getitem__(self, index):
        return self.pallets[index]

    def __setitem__(self, index, value):
        self.pallets[index] = value

    def __next__(self):
        try:
            result = self.pallets[self.index]
        except IndexError:
            self.index = 0
            raise StopIteration
        self.index += 1
        return result

    @property
    def last(self):
        try:
            return self.pallets[-1]
        except IndexError:
            return None

    def add_order_ware(self, order_ware):
        self.last.order_wares.append(order_ware)

    def append(self, pallet):
        self.pallets.append(pallet)

    def extend(self, pallets):
        self.pallets.extends(pallets)

    def order_wares(self):
        """Объедененые товары со всех паллет отборки"""
        order_wares = []
        for virtual_pallet in self.pallets:
            for order_ware in virtual_pallet.order_wares:
                find_order_ware = [x for x in order_wares if x.code == order_ware.code]
                if find_order_ware:
                    find_order_ware[0].get_count += order_ware.get_count
                else:
                    order_wares.append(order_ware)
        return order_wares

    def get_order_ware(self, ware_code):
        """Вернет отобранный товар с последней виртуальной паллеты"""
        try:
            return [x for x in self.last.order_wares if x.code == ware_code][0]
        except IndexError:
            return None

    def actual_order_ware(self, ware_code):
        """Венет отобранный товар с посчтанной отборкой со всех виртуальных паллет"""
        try:
            return [x for x in self.order_wares() if x.code == ware_code][0]
        except IndexError:
            return None


class Pallet(mongoengine.Document):
    """Паллеты отборки"""

    __wares: List[Ware] = []

    task_code = mongoengine.StringField()
    pallet_barcode = mongoengine.StringField()
    pallet_code = mongoengine.StringField()
    site_name = mongoengine.StringField()
    position = mongoengine.IntField()
    site_barcode = mongoengine.StringField()
    _wares = mongoengine.ListField(mongoengine.ReferenceField(Ware))
    not_pallet = mongoengine.BooleanField(default=False)  # Отсутв
    meta = {"strict": False, "collection": "picking_goods_pallet"}

    def __init__(self, *args, **values):
        super(Pallet, self).__init__(*args, **values)
        self.__wares = self._join_duplicate_wares()

    @property
    def wares(self):
        return self.__wares

    @wares.setter
    def wares(self, value):
        self.__wares = value

    def calculate_wares(self, order_wares):
        """Расчет отборки товара"""
        calculate_wares = []
        calculate_wares.extend(self.wares)

        for ware in self.wares:
            ware.total_count = (ware.order, ware.rest)[ware.rest < ware.order]
            rm_wares = []
            for ord_ware in order_wares:
                if ware.code == ord_ware.code:
                    if ware.rest <= 0 or ord_ware.order <= 0:
                        calculate_wares.remove(ware)
                        rm_wares.append(ware)
                        continue
                    ware.total_count = (ord_ware.order, ware.rest)[
                        ware.rest < ord_ware.order
                    ]

            if ware in rm_wares:
                continue
        self.wares = sorted(calculate_wares, key=lambda x: x.create_date)

    def _join_duplicate_wares(self):
        """
        Объеденяет дубликаты товаров с разными датами
        @:return list(Ware)
        """
        wares = []
        wares.extend(self._wares)
        _added_code = []

        def _find(find_ware, wares):
            if find_ware.code in _added_code:
                return False
            _wares = [x for x in wares if x.code == find_ware.code]
            res = (False, _wares)[len(_wares) > 1]
            if res:
                _added_code.append(find_ware.code)
            return res

        _found = []
        for ware in wares:
            _d = _find(ware, wares)
            if _d:
                _found.append(_d)

        for duplicate in _found:
            _ware = sorted(duplicate, key=lambda x: x.create_date)[0]
            ware = copy(_ware)
            ware.rest = reduce(lambda sum, x: x.rest + sum, duplicate, 0)
            for rm in duplicate:
                wares.remove(rm)
            wares.append(ware)
        return wares


class RunTimeTask(mongoengine.Document):
    """Промежутки выполнения задания"""

    start = mongoengine.DateTimeField(default=datetime.datetime.now())
    stop = mongoengine.DateTimeField(default=None)
    meta = {"strict": False, "collection": "picking_goods_runtime_task"}


class RunTimesTask(mongoengine.Document):
    """Обертка для промежутков заданий"""

    task_code = mongoengine.StringField()
    pause = mongoengine.BooleanField(default=False)
    all = mongoengine.ListField(mongoengine.ReferenceField(RunTimeTask))

    meta = {"strict": False, "collection": "picking_goods_runtimes_task"}


class PickingGoodsTaskQuerySet(mongoengine.QuerySet):
    """Менеджер запросов для задания отборки"""

    def get_task(self, user_id):
        """Получаем задачу"""
        active_task = API1CPicking.get_active_task(user_id)
        task = PickingGoodsTask.objects(active=True, user=user_id).first()
        if active_task and task and active_task.get("Number") == task.task_code:
            if task.is_update_cache or task.need_to_update or task.flag_load:
                task.update_cache()
                self.modify(last_update_cache=datetime.datetime.now(), flag_load=False)
            return task
        elif active_task and not task:
            return PickingGoodsTask.objects.create_task(user_id, task_1c=active_task)
        elif active_task and task and active_task.get("Number") != task.task_code:
            task.remove_task()
            return PickingGoodsTask.objects.create_task(user_id, task_1c=active_task)
        else:
            if task:
                task.remove_task()
            raise ErrorPickingTask(code=MessagesError.ERROR_NOT_ACTIVE_TASK)

    def create_task(self, user_id, code_num=None, task_1c=None):
        """
        Создает новую задачу
        @:return object PickingGoodsTask
        """
        auto_order = None
        picking_wares = None
        if not task_1c:
            auto_order, wares_list = API1CPicking.parse_code(code_num)
            picking_wares = API1CPicking.picking_wares(wares_list)
            create_data = dict(user=user_id, createNum=auto_order)
            task_1c = API1CPicking.post_auth_1c(
                API1CPicking.CREATE_TASK, data=create_data
            )

        task_code = task_1c.get("Number") or task_1c.get("orderCode")

        raw_data = API1CPicking.get_pallets(task_code)

        if not raw_data and picking_wares:
            # Если товаров в задании нет, добавляем
            add_wares_data = dict(Code=task_code, data=picking_wares, user=user_id)
            add_res = API1CPicking.post_auth_1c(
                API1CPicking.ADD_WARES_TO_TASK, data=add_wares_data
            )

            if not add_res and add_res.get("error"):
                raise ErrorPickingTask(code=MessagesError.ERROR_CREATE_TASK_1C)
        elif not raw_data and task_1c:
            API1CPicking.post_auth_1c(
                API1CPicking.CLOSE_TASK, data=dict(User=user_id, Code=task_code)
            )
            raise ErrorPickingTask(code=MessagesError.ERROR_NOT_WARES_FROM_PICKING)

        PickingGoodsTask.objects(user=user_id).modify(active=False)

        task = PickingGoodsTask.objects.create(
            user=user_id,
            task_code=task_code,
            auto_order=auto_order or "",  # FIXME Номер автозаказа не нужен
        )
        pallets = task.save_and_return_pallets()

        if not pallets:
            task.close_task()
            raise ErrorPickingTask(code=MessagesError.ERROR_NOT_WARES_FROM_PICKING)
        task.create_virtual_pallet()
        task.create_trash_pallet()
        run_times = RunTimesTask.objects.create(
            task_code=task.task_code, all=[RunTimeTask.objects.create()]
        )
        task.modify(run_times=run_times, pallets=pallets)

        return task


class PickingGoodsTask(Document1c):
    """Задание отборки"""

    # user = mongoengine.ReferenceField(RequestAuth)  TODO: Сделать авторизацию
    _virtual_pallets = mongoengine.ListField(mongoengine.ReferenceField(VirtualPallet))
    flag_load = mongoengine.BooleanField(default=False)
    user = mongoengine.IntField()
    task_code = mongoengine.StringField()
    auto_order = mongoengine.StringField()

    pallets = mongoengine.ListField(
        mongoengine.ReferenceField(Pallet), reverse_delete_rule=mongoengine.CASCADE
    )
    # Текущий паллет
    current_pallet = mongoengine.ReferenceField(Pallet)
    # Мусорная паллета
    trash_virtual_pallet = mongoengine.ReferenceField(VirtualPallet)
    # Паллет после которого вернулись назад
    return_pallet = mongoengine.ReferenceField(Pallet)
    is_next = mongoengine.BooleanField(default=False)
    create_date = mongoengine.DateTimeField(default=datetime.datetime.now())
    active = mongoengine.BooleanField(default=True)  # Активная задача
    run_times = mongoengine.ReferenceField(RunTimesTask)

    need_to_update = mongoengine.BooleanField(default=False)  # Флаг на обновление кеша

    meta = {
        "strict": False,
        "queryset_class": PickingGoodsTaskQuerySet,
        "collection": "picking_goods_task",
    }

    def __init__(self, *args, **values):
        super(PickingGoodsTask, self).__init__(*args, **values)
        self.__iter_virtual_pallet = VirtualPallets(self._virtual_pallets)

    @property
    def virtual_pallets(self):
        return self.__iter_virtual_pallet

    def update_cache(self):
        try:
            current_pallet_barcode = getattr(
                self.current_pallet, "pallet_barcode", None
            )
        except mongoengine.errors.DoesNotExist:
            self.current_pallet = None
            current_pallet_barcode = None
        try:
            return_pallet_barcode = getattr(self.return_pallet, "pallet_barcode", None)
        except mongoengine.errors.DoesNotExist:
            self.return_pallet = None
            return_pallet_barcode = None

        for p in self.pallets:
            for w in getattr(p, "wares", []):
                if hasattr(w, "delete"):
                    w.delete()
            if hasattr(p, "delete"):
                p.delete()
        pallets = self.save_and_return_pallets()
        if pallets:
            self.pallets = pallets
            if current_pallet_barcode:
                try:
                    self.current_pallet = [
                        x for x in pallets if x.pallet_barcode == current_pallet_barcode
                    ][0]
                except IndexError:
                    self.current_pallet = None
            if return_pallet_barcode:
                try:
                    self.return_pallet = [
                        x for x in pallets if x.pallet_barcode == return_pallet_barcode
                    ][0]
                except IndexError:
                    self.return_pallet = None

            self.last_update_cache = datetime.datetime.now()
            self.need_to_update = False
            self.save()
        else:
            self.close_task()
            raise ErrorPickingTask(code=MessagesError.ERROR_NOT_WARES_FROM_PICKING)

    def pause(self):
        self.run_times.modify(pause=True)
        run_time = self.run_times.all[-1]
        run_time.modify(stop=datetime.datetime.now())

    def resume(self):
        self.run_times.pause = False
        self.run_times.all.append(RunTimeTask.objects.create())
        self.need_to_update = True
        self.save()
        self.run_times.save()

    def rm_pallet(self):
        res = API1CPicking.post_auth_1c(
            API1CPicking.RM_PALLET,
            data=dict(userId=self.user, barcode=self.current_pallet.pallet_barcode),
        )
        if res and (res.get("error") == "false" or res.get("error") is False):
            self.current_pallet.not_pallet = True
            self.current_pallet.save()
            self.is_next = True
            self.save()
            return True
        else:
            raise ErrorPickingTask(code=MessagesError.ERROR_REMOVE_PALLET)

    def create_virtual_pallet(self):
        """Создаст виртуальный паллет"""
        data = dict(User=str(self.user), Code=self.task_code)
        res = API1CPicking.post_auth_1c(API1CPicking.CREATE_VIRTUAL_PALLET, data=data)

        if not res or res.get("error"):
            raise ErrorPickingTask(code=MessagesError.ERROR_CREATE_VIRTUAL_PALLET)

        pallet_data = dict(
            barcode=res.get("palletBarcode"), code=str(res.get("palletCode"))
        )
        virtual_pallet = VirtualPallet.objects.create(**pallet_data)
        self._virtual_pallets.append(virtual_pallet)
        self._virtual_pallets = list(set(self._virtual_pallets))
        self.__iter_virtual_pallet.pallets = self._virtual_pallets
        self.save()
        return True

    def create_trash_pallet(self):
        """Виртуальная паллета мусорка"""
        res = API1CPicking.get_auth_1c(API1CPicking.GET_TRASH_PALLET)
        if res and not res.get("error"):
            self.trash_virtual_pallet = VirtualPallet.objects.create(
                barcode=res.get("palletBarcode"), code=str(res.get("palletCode"))
            )
            self.save()
        else:
            raise ErrorPickingTask(MessagesError.ERROR_GET_TRASH_PALLET)

    def move_to_trash_ware(self, wares_data):
        """Перемещает товары в корзину(мусорную паллету)"""
        wares = []
        for _ware in wares_data:
            for ware in self.current_pallet.wares:
                # Проверяем что товар еще не добавлен на случай задвоения из 1с
                is_ware = [x for x in wares if x.code == ware.code]

                if _ware["ware_code"] == ware.code and not is_ware:
                    ware.amount = _ware.get("amount") or ware.rest
                    wares.append(ware)
        send_data = (
            dict(name=ware.name, code=ware.code, amount=ware.amount) for ware in wares
        )

        if wares and self.wares_change(send_data, self.trash_virtual_pallet.barcode):
            self.trash_virtual_pallet.order_wares.extend(ware)
            self.current_pallet.wares = [
                x for x in self.current_pallet.wares if x not in wares
            ]
            self.current_pallet.save()
            return True
        else:
            raise ErrorPickingTask(code=MessagesError.ERROR_REMOVE_WARE)

    def remove_task(self):
        for model in (Pallet, Ware):
            model.objects(task_code=self.task_code).delete()
        self.delete()

    def wares_change(self, wares, pallet_barcode=None):
        """Перемещает товары в 1с"""
        pallet_barcode = pallet_barcode or self.virtual_pallets.last.barcode
        wares_set = [
            dict(
                WCODE=ware["code"],
                WNAME=ware["name"],
                customAmount=ware["amount"],
                selectedPallet=pallet_barcode,
            )
            for ware in wares
        ]
        data = dict(
            barcode=self.current_pallet.pallet_barcode,
            typeChanging="relocate",
            userId=self.user,
            waresSet=wares_set,
        )
        res = API1CPicking.post_auth_1c(API1CPicking.WARES_CHANGE, data=data)
        if res and isinstance(res, dict) and res.get("error"):
            return False
        return True

    def relocate_ware(self, wares_data, flag_remove=True):
        """Перемещает товар на виртуальную палету"""
        wares = []
        for _ware in wares_data:
            for ware in self.current_pallet.wares:
                # Проверяем что товар еще не добавлен, на случай задвоения из 1с
                is_ware = [x for x in wares if x.code == ware.code]

                if _ware["ware_code"] == ware.code and not is_ware:
                    amount = Decimal(str(_ware["amount"]))
                    actual_order_ware = self.virtual_pallets.actual_order_ware(
                        ware.code
                    )

                    get_count = ware.get_count
                    order = ware.total_count - amount

                    if actual_order_ware:
                        get_count = actual_order_ware.get_count
                        order = actual_order_ware.order

                    future_get_count = amount + get_count
                    # Если будущая отб. превышает нужное количество отборки то присв. сколько осталость отобрать
                    ware.amount = (amount, order)[future_get_count > ware.total_count]
                    ware.actual_get_count = future_get_count
                    if ware.amount < 1:
                        continue
                    wares.append(ware)
        send_data = [
            dict(name=ware.name, code=ware.code, amount=ware.amount) for ware in wares
        ]

        trash_wares = []

        if wares and self.wares_change(send_data):
            if API1CPicking.move(send_data, self):
                for ware in wares:
                    order_ware_data = dict(
                        virtual_pallet_barcode=self.virtual_pallets.last.barcode,
                        task_code=self.task_code,
                        code=ware.code,
                        name=ware.name,
                    )
                    order_ware = self.virtual_pallets.get_order_ware(
                        ware.code
                    ) or OrderWare(**order_ware_data)
                    order_ware.get_count += ware.amount
                    order_ware.total_count = ware.total_count
                    order_ware.pallets.append(self.current_pallet)
                    order_ware.pallets = [p for p in set(order_ware.pallets)]
                    order_ware.save()

                    ware.rest = ware.rest - ware.amount
                    # помечаем что товара не хватает
                    if flag_remove:
                        ware.not_enough = ware.rest > 0 and order_ware.order > 0

                    if ware.not_enough:
                        trash_wares.append(dict(ware_code=ware.code, amount=ware.rest))

                    ware.save()

                    self.virtual_pallets.last.order_wares.append(order_ware)
                    self.virtual_pallets.last.order_wares = [
                        ow for ow in set(self.virtual_pallets.last.order_wares)
                    ]

                self.virtual_pallets.last.save()
                self.save()
                if trash_wares:
                    self.move_to_trash_ware(trash_wares)
                return True
        raise ErrorPickingTask(code=MessagesError.ERROR_RELOCATE_WARE)

    def relocate_ware_to_pallet(self, ware_code, amount, pallet_barcode):
        """Перемещает товар на другую паллету"""
        try:
            ware = [x for x in self.current_pallet.wares if x.code == ware_code][0].code
            ware = dict(code=ware.code, name=ware.name)
        except IndexError:
            ware_info = self.barcode_info(ware_code)
            ware = dict(code=ware_info["data"]["code"], name=ware_info["data"]["name"])
        try:
            to_pallet = [x for x in self.pallets if x.pallet_barcode == pallet_barcode][
                0
            ].pallet_barcode
        except IndexError:
            to_pallet = pallet_barcode

        ware["amount"] = amount

        if to_pallet and self.wares_change([ware], to_pallet):
            self.current_pallet.wares = [
                x for x in self.current_pallet.wares if x.code != ware_code
            ]
            self.current_pallet.save()
            return True
        else:
            raise ErrorPickingTask(message="Ошибка перемещения товара %s" % ware_code)

    def close_task(self):
        """Закрыть задачу"""
        data = dict(User=self.user, Code=self.task_code)
        res = API1CPicking.post_auth_1c(API1CPicking.CLOSE_TASK, data=data)
        if res and not res.get("error"):
            # task.modify(active=False)
            self.remove_task()
            return True
        return False

    def save_and_return_pallets(self):
        """Сохраняем/Обновлям паллеты"""
        raw_data = API1CPicking.get_pallets(self.task_code)
        wares = API1CPicking.process_raw_data(raw_data) or []
        pallets = []
        for item in wares:
            try:
                pallet = [
                    x for x in pallets if x.pallet_barcode == item["pallet_barcode"]
                ][0]
            except IndexError:
                pallet = Pallet(
                    task_code=self.task_code, pallet_barcode=item["pallet_barcode"]
                )

            for k, v in list(item.items()):
                if hasattr(pallet, k):
                    setattr(pallet, k, v)

            ware_data = dict(
                task_code=self.task_code,
                code=item["code"],
                create_date=item["create_date"],
                name=item["name"],
                total_count=item["total_count"],
                get_count=item["get_count"],
                rest=item["rest"],
            )

            ware = Ware.objects.create(**ware_data)
            pallet._wares.append(ware)
            if not [x for x in pallets if x == pallet]:
                pallets.append(pallet)
        list(map(lambda p: p.save(), pallets))
        return pallets

    def next_pallet(self, order_wares):
        # Следующий паллет

        current_pallet = self.current_pallet
        pallets = sorted(self.pallets, key=lambda x: (x.site_name, x.position))

        if not pallets:
            return dict(complete=True)

        if not current_pallet:
            next_pallet = pallets[0]
        else:
            index = [p.pallet_barcode for p in pallets].index(
                current_pallet.pallet_barcode
            )
            if self.is_next:
                try:
                    next_index = index + 1
                    # Ищем неотобранные товары на паллете
                    not_enough_wares = [x for x in current_pallet.wares if x.not_enough]
                    if not_enough_wares:
                        # Если есть не достающие товары на текущей паллете,
                        # то ищем есть ли товары на предыдущих паллетах
                        # ищем нужные паллеты (:index)
                        filtered_pallets = [
                            x
                            for x in [
                                x
                                for x in pallets[:index]
                                if not x.not_pallet and x.wares
                            ]
                            if self.__filter_pallets(x, not_enough_wares)
                        ]
                        # если нашлись паллеты с нужным товаров
                        # Берем самую ближнюю к текущей
                        if filtered_pallets:
                            self.return_pallet = self.pallets[next_index]
                            next_index = max(
                                [self.pallets.index(p) for p in filtered_pallets]
                            )
                    else:
                        if self.return_pallet:
                            next_index = self.pallets.index(self.return_pallet)
                            self.modify(return_pallet=None)

                    next_pallet = pallets[next_index]

                    while next_pallet.not_pallet or not next_pallet.wares:
                        # Если паллета отстутсвует или на ней нет товаров, то
                        # берем следующею до тех пор пока не подойдет по условию
                        next_index = +1
                        next_pallet = pallets[next_index]

                except IndexError:
                    return dict(complete=True)
            else:
                next_pallet = current_pallet

        self.current_pallet = next_pallet
        self.is_next = False
        self.save()

        next_pallet.calculate_wares(order_wares)

        if not next_pallet.wares:
            # Если на паллете нечего отбирать то идем к следующей
            self.modify(is_next=True)
            return self.next_pallet(order_wares)

        return next_pallet

    def __filter_pallets(self, desired_pallet, not_enough_wares):
        # Ищем паллеты с нужным количеством товара
        for not_enough_ware in not_enough_wares:
            for ware in desired_pallet.wares:
                if ware.code == not_enough_ware.code and not ware.not_enough:
                    return True
        return False
