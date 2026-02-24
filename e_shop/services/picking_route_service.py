from typing import Any, Dict, List, Tuple

from e_shop.api_1c import API1CESHOP
from e_shop.models import Order, OrderWare, Picking, Zone
from e_shop.serializers import OrderBoxSerializer, OrderWareSerializer


def get_route_orders(picking: Picking):
    order_wares_by_site: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    no_site_wares: Dict[str, List[Dict[str, Any]]] = {}

    for order in picking.orders:
        if order.pause:
            continue

        for order_ware in order.order_wares:
            if not order_ware.replaced:
                order_ware_site_info = order_ware.get_site_info()
                segment = order_ware.get_segment()
                if order_ware_site_info:
                    _fill_order_wares_by_site(
                        picking,
                        order,
                        order_ware,
                        order_ware_site_info,
                        order_wares_by_site,
                        segment,
                    )
                else:
                    item = _create_no_site_ware(picking, order, order_ware, segment)
                    no_site_wares.setdefault(segment.strip(), []).append(item)

    route = build_route(picking.zones, order_wares_by_site, no_site_wares)
    return {
        "guid_1c": picking.guid_1c,
        "route": route,
        "no_site": [],
        "comments": {o.order_id: o.comment for o in picking.orders},
    }


def _create_no_site_ware(
    picking: Picking, order: Order, order_ware: OrderWare, segment: str
):
    return {
        "id": str(order.pk),
        "number": order.number,
        "order_id": order.order_id,
        "sourceType": order.source_type.value,
        "boxes": [
            OrderBoxSerializer(box).data
            for box in order.boxes
            if box.picking.id == picking.pk
        ],
        "rack_code": "",
        "side": "",
        "pallet": "",
        "ware": OrderWareSerializer(order_ware).data,
        "site_name": "",
        "site_barcode": "",
        "segment": segment,
    }


def _fill_order_wares_by_site(
    picking: Picking,
    order: Order,
    order_ware,
    order_ware_site_info,
    order_items: dict,
    segment: str,
):
    for site in order_ware_site_info:
        _code, _side, _pallet = site.get_parts()
        item = {
            "id": str(order.pk),
            "number": order.number,
            "order_id": order.order_id,
            "boxes": [
                OrderBoxSerializer(box).data
                for box in order.get_boxes_by_picking(picking)
            ],
            "rack_code": _code,
            "side": _side,
            "pallet": _pallet,
            "ware": OrderWareSerializer(order_ware).data,
            "site_name": site.name,
            "site_barcode": site.barcode,
            "segment": segment,
        }
        order_items.setdefault((segment.strip(), _code), []).append(item)


def _get_picking_status_from_1c(picking: Picking):
    """Проверяет статус задания отборки в 1С."""
    task = API1CESHOP.get_task(picking.guid_1c)
    if task.get("error", False):
        return None

    return task["status"]


def _complete_picking(picking: Picking):
    """Завершить отборку."""
    _complete_picking_orders(picking)
    picking.modify(active=False)


def _complete_picking_orders(picking: Picking):
    """Завершить все заказы отборки."""
    for order in picking.orders:
        if not order.pause and order.picked:
            order.modify(_complete=True)


def build_route(zones: List[Zone], orders: dict, orders_without_site: dict):
    """Формирует маршрут со всеми данными."""
    route = []
    for zone in zones:
        element = dict(
            id=str(zone.pk),
            name=zone.name,
            racks=[],
            segments={s.code: True for s in zone.segments},
        )
        for segment, rack in [
            (segment.code, rack.code)
            for segment in zone.segments
            for rack in zone.racks
        ]:
            if (segment, rack) in orders:
                r = orders.pop((segment, rack))
                wares = list(filter(lambda x: x["name"] == segment, element["racks"]))
                if wares:
                    wares[0]["wares"].extend(r)
                else:
                    element["racks"].append(dict(name=segment, wares=r))
        for segment in zone.segments:
            while segment.code in dict(orders.keys()):
                r = orders.pop((segment.code, dict(orders.keys()).get(segment.code)))
                wares = list(
                    filter(lambda x: x["name"] == segment.code, element["racks"])
                )
                if wares:
                    wares[0]["wares"].extend(r)
                else:
                    element["racks"].append(dict(name=segment.code, wares=r))
            if segment.code in orders_without_site:
                r = orders_without_site.pop(segment.code)
                wares = list(
                    filter(lambda x: x["name"] == segment.code, element["racks"])
                )
                if wares:
                    wares[0]["wares"].extend(r)
                else:
                    element["racks"].append(dict(name=segment.code, wares=r))

        element["racks"].sort(key=lambda x: x["name"])
        route.append(element)

    without_zone = [dict(name=k[0], wares=v) for k, v in list(orders.items())]
    without_zone.extend(
        [dict(name=k, wares=v) for k, v in list(orders_without_site.items())]
    )
    without_zone.sort(key=lambda x: x["name"])
    route.append(dict(id=None, name="Вне зон", racks=without_zone))
    return route
