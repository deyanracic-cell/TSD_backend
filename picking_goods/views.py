# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import logging
import functools

from rest_framework import viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from picking_goods.exceptions import ErrorPickingTask
from picking_goods.models import PickingGoodsTask
from .serializers import PalletSerializer

logger = logging.getLogger(__name__)


def check_active_task(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        user_id = (
            request.COOKIES.get("userid")
            or request.data.get("user_id")
            or request.GET.get("user_id")
        )
        try:
            task = PickingGoodsTask.objects.get_task(user_id=user_id)
            task.modify(flag_load=True)
            res = method(self, request, task)
            task.modify(flag_load=False)
            return res
        except (ErrorPickingTask, AssertionError) as e:
            try:
                code = getattr(e, "code")
            except AttributeError:
                code = None

            return Response(dict(error=True, code=code, message=e.message))

    return wrapper


class PickingGoodsTaskView(viewsets.ViewSet):
    """Отборка"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME

    actions = dict(REMOVE="remove", RELOCATE="relocate")

    @action(detail=True)
    def create_task(self, request):
        try:
            user_id = request.COOKIES.get("userid") or request.data.get("user_id")
            code_num = request.data.get("code")
            task = PickingGoodsTask.objects.create_task(user_id, code_num=code_num)
            return Response(
                dict(
                    task_code=task.task_code,
                    auto_order=task.auto_order,
                    create_date=task.create_date,
                    virtual_pallet=task.virtual_pallets.last.barcode,
                )
            )
        except ErrorPickingTask as e:
            return Response(dict(error=True, message=e.message))

    @action(detail=True)
    @check_active_task
    def end_piking_pallet(self, request, task):
        """
        @:deprecated (Т.к завершается автоматически по апи next)
        Завершаем отборку на текущей паллете
        Разрещаем взять следующую
        """
        task.modify(is_next=True)
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def not_pallet(self, request, task):
        """Отсутсвует паллет"""
        task.rm_pallet()
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def get_task(self, request, task):
        """Получить задачу"""
        return Response(
            dict(
                success=True,
                task_code=task.task_code,
                auto_order=task.auto_order,
                create_date=task.create_date,
                virtual_pallet=task.virtual_pallets.last.barcode,
                trash_pallet=task.trash_virtual_pallet.barcode,
            )
        )

    @action(detail=True)
    @check_active_task
    def close_task(self, request, task):
        """Закрыть задачу"""
        task.close_task()
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def relocate_ware_to_pallet(self, request, task):
        """Перемещает товар на другую паллету"""
        ware_code = request.data.get("ware_code")
        pallet_barcode = request.data.get("pallet_barcode")
        amount = request.data.get("amount")
        amount = None if amount and amount <= 0 else float(amount)
        assert amount, "Количество не может быть менее 1"
        task.relocate_ware_to_pallet(ware_code, amount, pallet_barcode)
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def new_virtual_pallet(self, request, task):
        """Создает новый виртуальный паллет"""
        task.create_virtual_pallet()
        return Response(
            dict(
                success=True,
                error=False,
                virtual_pallet=task.virtual_pallets.last.barcode,
            )
        )

    @action(detail=True)
    @check_active_task
    def wares_action(self, request, task):
        """Обработчик действий для товаров"""
        wares = request.data.get("wares")
        flag_remove = bool(request.data.get("remove", True))
        assert wares, "Нет товаров!"
        relocate_wares = []
        remove_wares = []

        if wares and isinstance(wares, (list, tuple)):
            # Оставляем только уникальные значения
            for ware in map(dict, set(tuple(sorted(d.items())) for d in wares)):
                if ware.get("action") == self.actions["RELOCATE"]:
                    relocate_wares.append(ware)
                elif ware.get("action") == self.actions["REMOVE"]:
                    remove_wares.append(ware)
                else:
                    remove_wares.append(
                        dict(
                            error=True,
                            ware_code=ware.get("ware_code"),
                            message="Действие %s не найдено" % ware.get("action"),
                        )
                    )
        assert relocate_wares or remove_wares, "Нет товаров для премещения/удаления"

        wares_response = []
        if relocate_wares:
            try:
                task.relocate_ware(relocate_wares, flag_remove)
            except ErrorPickingTask as e:
                wares_response.append(
                    dict(action=self.actions["RELOCATE"], message=e.message, error=True)
                )
        if remove_wares:
            try:
                task.move_to_trash_ware(remove_wares)
            except ErrorPickingTask as e:
                wares_response.append(
                    dict(action=self.actions["REMOVE"], message=e.message, error=True)
                )

        response = dict(success=True, error=False, wares=wares_response)
        if flag_remove:
            task.modify(is_next=True)
        return Response(response)

    @action(detail=True)
    @check_active_task
    def pause_task(self, request, task):
        """Приостановить задачу"""
        task.pause()
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def resume_task(self, request, task):
        """Возобновить задачу"""
        task.resume()
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def update_cache(self, request, task):
        """Очистить кеш"""
        task.update_cache()
        return Response(dict(success=True, error=False))

    @action(detail=True)
    @check_active_task
    def get_next_pallet(self, request, task):
        order_wares = task.virtual_pallets.order_wares()

        response = task.next_pallet(order_wares)

        if not isinstance(response, dict):
            serializer = PalletSerializer(response)
            response = serializer.data
            response.update(
                virtual_pallet=task.virtual_pallets.last.barcode,
                pause=task.run_times.pause,
            )
        return Response(response)

    @action(detail=True)
    @check_active_task
    def all_pallets(self, request, task):
        pallets = sorted(task.pallets, key=lambda x: (x.site_name, x.position))
        response = []
        order_wares = task.virtual_pallets.order_wares()
        for p in pallets:
            p.calculate_wares(order_wares)
            response.append(PalletSerializer(p).data)
        return Response(response)
