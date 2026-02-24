import datetime

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from itertools import chain
from typing import Dict, List

from e_shop.constants.orders import DEFAULT_TIME_SLOT
from e_shop.models import (
    Order,
    OrderClient,
    OrderSourceTypes,
    OrderStatus,
    OrderWare,
    Ware,
    TimeSlot,
)
from e_shop.services.bitrix_shop_api_service import BitrixShopApi


def get_or_load_order(order_id: str) -> Order:
    """Создает новый заказ из CRM и 1c"""
    order = Order.objects.filter(order_id=order_id).first()
    if order:
        return order

    _order = BitrixShopApi.get_order(int(order_id))

    _wares_data = []
    for _ware in _order["products"]:
        _wares_data.append(dict(code=_ware["code"], name=""))
        for _analog in _ware["analogs"]:
            _wares_data.append(dict(code=_analog["code"], name=""))

    ware_codes = [ware_data["code"] for ware_data in chain(_wares_data)]
    wares = _update_or_create_wares_in_threads(ware_codes)

    order_wares = []
    for _order_ware in _order["products"]:
        try:
            ware = wares[_order_ware["code"]]
            ware.modify(picture=_order_ware["picture"])
            analogs = [
                {"price": w["price"], "ware": wares[w["code"]]}
                for w in _order_ware["analogs"]
                if wares[w["code"]]
            ]
            order_ware = OrderWare(
                ware=ware,
                required=_order_ware["required"],
                quantity=Decimal(str(_order_ware["quantity"])),
                measure=_order_ware["measure"],
                price=Decimal(str(_order_ware["price"])),
                analogs=analogs,
            )
            order_wares.append(order_ware)
        except KeyError:
            continue

    client_dict: Dict[str, str] = {"name": "", "email": "", "phone": "", "address": ""}
    client_dict.update(_order.get("client", {}))
    client = OrderClient(**client_dict)

    order = Order.objects.create_or_update(
        weight=Decimal(str(_order["weightProd"])),
        time_slot=TimeSlot(
            start=datetime.datetime.strptime(_order["timeslot"], "%d.%m.%Y %H:%M:%S"),
            end=datetime.datetime.strptime(_order["timeslot"], "%d.%m.%Y %H:%M:%S")
            + DEFAULT_TIME_SLOT,
        ),
        route_id=_order["way"],
        order_id=str(_order["id"]),
        order_wares=order_wares,
        url=BitrixShopApi.get_order_url(int(order_id)),
        comment=_order["comment"],
        self_delivery=_order.get("selfDelivery", False),
        client=client,
        source_type=OrderSourceTypes.OLDSHOP,
        status=OrderStatus.PICKING_WAIT,
    )
    return order


def _update_or_create_wares_in_threads(ware_codes: List[str]) -> Dict[str, Ware]:
    wares = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        wares = list(pool.map(Ware.objects.get_by_code, ware_codes))
    return {ware.code: ware for ware in wares if ware}
