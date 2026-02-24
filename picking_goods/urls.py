from django.urls import re_path
from .views import PickingGoodsTaskView


urlpatterns = [
    # POST: Создать задание
    # params: {"user_id": 15}
    re_path(r"^create-task", PickingGoodsTaskView.as_view({"post": "create_task"})),
    # GET: Активное задание
    # params: {"user_id": 15}
    re_path(r"^active-task", PickingGoodsTaskView.as_view({"get": "get_task"})),
    # POST: Закрыть задачу
    # body: {"user_id": 15}
    re_path(r"^close-task", PickingGoodsTaskView.as_view({"post": "close_task"})),
    # POST: Создать виртуальный паллет
    # body: {"user_id": 15}
    re_path(
        r"^new-virtual-pallet",
        PickingGoodsTaskView.as_view({"post": "new_virtual_pallet"}),
    ),
    # GET: Следующий паллет
    # params: {"user_id": 15}
    re_path(r"^next", PickingGoodsTaskView.as_view({"get": "get_next_pallet"})),
    # GET: @deprecated: Все паллеты в задании
    # params: {"user_id": 15}
    re_path(r"^pallets", PickingGoodsTaskView.as_view({"get": "all_pallets"})),
    # POST:  Отсутсвует паллет
    # body: {"user_id": 15}
    re_path(r"^not-pallet", PickingGoodsTaskView.as_view({"post": "not_pallet"})),
    # POST: Обработчик экшенов для товаров
    # body: {
    #   "user_id": 15,
    #   "wares": [
    #        {
    #             "ware_code": str
    #             "action": str('remove' | 'not-enough' | 'relocate')
    #             "amount"?: int
    #         }
    #      ]
    # }
    re_path(r"^wares-action", PickingGoodsTaskView.as_view({"post": "wares_action"})),
    # POST: Переместить товар на паллету
    # body: {"user_id": 15, "ware_code": "Код товара", amount: 2, pallet_barcode: "EE00"}
    re_path(
        r"^relocate-ware-to-pallet",
        PickingGoodsTaskView.as_view({"post": "relocate_ware_to_pallet"}),
    ),
    # POST: @deprecated: Завершить паллету
    # body: {"user_id": 15}
    re_path(
        r"^end-picking-pallet",
        PickingGoodsTaskView.as_view({"post": "end_piking_pallet"}),
    ),
    # POST: Поставить задачу на паузу
    # body: {"user_id": 15}
    re_path(r"^pause", PickingGoodsTaskView.as_view({"post": "pause_task"})),
    # POST: Возобновить задачу
    # body: {"user_id": 15}
    re_path(r"^resume", PickingGoodsTaskView.as_view({"post": "resume_task"})),
    # POST: обновить кэш
    # body: {"user_id": 15}
    re_path(r"^update-cache", PickingGoodsTaskView.as_view({"post": "update_cache"})),
]
