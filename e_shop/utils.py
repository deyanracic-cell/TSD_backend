from typing import List

from e_shop.models import Order


def sort_orders_by_time_and_quantity(orders: List[Order]) -> List[Order]:
    """
    Сортирует заказы по времени окончания доставки и количеству товаров.

    Логика сортировки:
    1. Первично: по time_slot.end (ближайшие первыми)
    2. Вторично: по количеству товаров (больше товаров - выше)

    Args:
        orders: Список заказов для сортировки

    Returns:
        Отсортированный список заказов
    """
    return sorted(
        orders, key=lambda order: (order.time_slot.end, -len(order.order_wares))
    )
