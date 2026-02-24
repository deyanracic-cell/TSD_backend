from datetime import timedelta

import pytest
from decimal import Decimal

from django.utils import timezone

from e_shop.models import Order, OrderWare, WarePicking, WarePickingMark, Ware, TimeSlot
from e_shop.utils import sort_orders_by_time_and_quantity


@pytest.fixture
def mock_ware():
    """Создает мок товара для тестов."""
    ware = Ware()
    ware.id = "test_ware_id"
    ware.code = "TEST001"
    ware.name = "Test Ware"
    return ware


@pytest.fixture
def order_with_marks(mock_ware):
    """Создает заказ с марками."""
    order = Order()
    order.order_id = "test_order_1"
    order.number = "ORD001"

    # Создаем OrderWare с марками
    order_ware = OrderWare()
    order_ware.ware = mock_ware
    order_ware.barcode = "1234567890"
    order_ware.quantity = Decimal("1.000")

    # Создаем WarePicking с марками
    ware_picking = WarePicking()
    ware_picking.ware = mock_ware
    ware_picking.barcode = "1234567890"
    ware_picking.quantity = Decimal("1.000")

    # Добавляем марки
    mark1 = WarePickingMark(
        mark="MARK001", mark_type="type1", quantity=Decimal("1.000")
    )
    mark2 = WarePickingMark(
        mark="MARK002", mark_type="type2", quantity=Decimal("1.000")
    )
    ware_picking.marks = [mark1, mark2]

    order_ware.ware_pickings = [ware_picking]
    order.order_wares = [order_ware]

    return order


@pytest.fixture
def order_without_marks(mock_ware):
    """Создает заказ без марок."""
    order = Order()
    order.order_id = "test_order_2"
    order.number = "ORD002"

    order_ware = OrderWare()
    order_ware.ware = mock_ware
    order_ware.barcode = "1234567890"
    order_ware.quantity = Decimal("1.000")

    ware_picking = WarePicking()
    ware_picking.ware = mock_ware
    ware_picking.barcode = "1234567890"
    ware_picking.quantity = Decimal("1.000")
    ware_picking.marks = []

    order_ware.ware_pickings = [ware_picking]

    return order


@pytest.fixture
def order_with_multiple_wares(mock_ware):
    """Создает заказ с несколькими товарами и марками."""
    order = Order()
    order.order_id = "test_order_3"
    order.number = "ORD003"

    # Первый товар с марками
    order_ware1 = OrderWare()
    order_ware1.ware = mock_ware
    order_ware1.barcode = "1234567890"
    order_ware1.quantity = Decimal("1.000")

    ware_picking1 = WarePicking()
    ware_picking1.ware = mock_ware
    ware_picking1.barcode = "1234567890"
    ware_picking1.quantity = Decimal("1.000")
    mark1 = WarePickingMark(
        mark="MARK001", mark_type="type1", quantity=Decimal("1.000")
    )
    ware_picking1.marks = [mark1]
    order_ware1.ware_pickings = [ware_picking1]

    # Второй товар с другими марками
    order_ware2 = OrderWare()
    order_ware2.ware = mock_ware
    order_ware2.barcode = "0987654321"
    order_ware2.quantity = Decimal("2.000")

    ware_picking2 = WarePicking()
    ware_picking2.ware = mock_ware
    ware_picking2.barcode = "0987654321"
    ware_picking2.quantity = Decimal("2.000")
    mark2 = WarePickingMark(
        mark="MARK002", mark_type="type2", quantity=Decimal("2.000")
    )
    mark3 = WarePickingMark(
        mark="MARK003", mark_type="type3", quantity=Decimal("1.000")
    )
    ware_picking2.marks = [mark2, mark3]
    order_ware2.ware_pickings = [ware_picking2]

    order.order_wares = [order_ware1, order_ware2]

    return order


class TestAddedMark:
    def test_is_added_mark_returns_true_when_mark_exists(self, order_with_marks):
        """Тест: метод возвращает True, когда марка существует в заказе."""
        assert order_with_marks.is_added_mark("MARK001") is True
        assert order_with_marks.is_added_mark("MARK002") is True

    def test_is_added_mark_returns_false_when_mark_not_exists(self, order_with_marks):
        """Тест: метод возвращает False, когда марка не существует в заказе."""
        assert order_with_marks.is_added_mark("MARK999") is False
        assert order_with_marks.is_added_mark("") is False

    def test_is_added_mark_returns_false_when_no_marks(self, order_without_marks):
        """Тест: метод возвращает False, когда в заказе нет марок."""
        assert order_without_marks.is_added_mark("MARK001") is False
        assert order_without_marks.is_added_mark("ANY_MARK") is False

    def test_is_added_mark_with_multiple_wares(self, order_with_multiple_wares):
        """Тест: метод корректно работает с несколькими товарами в заказе."""
        # Марки из первого товара
        assert order_with_multiple_wares.is_added_mark("MARK001") is True

        # Марки из второго товара
        assert order_with_multiple_wares.is_added_mark("MARK002") is True
        assert order_with_multiple_wares.is_added_mark("MARK003") is True

        # Несуществующая марка
        assert order_with_multiple_wares.is_added_mark("MARK999") is False

    def test_is_added_mark_with_empty_order(self):
        """Тест: метод возвращает False для пустого заказа."""
        order = Order()
        order.order_id = "test_order_empty"
        order.number = "ORD_EMPTY"
        order.order_wares = []

        assert order.is_added_mark("MARK001") is False
        assert order.is_added_mark("ANY_MARK") is False


class TestOrderSorting:
    """Тесты для сортировки заказов по времени и количеству товаров."""

    def test_sort_combined_time_and_items(self, mock_ware) -> None:
        """Тест: комбинированная сортировка - сначала по времени, потом по количеству."""
        # Ожидаемый порядок:
        # 1. order3 (1ч, 4 товара)
        # 2. order2 (1ч, 2 товара)
        # 3. order4 (2ч, 3 товара)
        # 4. order1 (2ч, 1 товар)

        now = timezone.now()

        order1 = Order()
        order1.order_id = "order_1"
        order1.time_slot = TimeSlot(start=now, end=now + timedelta(hours=2))
        order1.order_wares = [OrderWare(ware=mock_ware, quantity=Decimal("1"))]

        order2 = Order()
        order2.order_id = "order_2"
        order2.time_slot = TimeSlot(start=now, end=now + timedelta(hours=1))
        order2.order_wares = [
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
        ]

        order3 = Order()
        order3.order_id = "order_3"
        order3.time_slot = TimeSlot(start=now, end=now + timedelta(hours=1))
        order3.order_wares = [
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
        ]

        order4 = Order()
        order4.order_id = "order_4"
        order4.time_slot = TimeSlot(start=now, end=now + timedelta(hours=2))
        order4.order_wares = [
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
            OrderWare(ware=mock_ware, quantity=Decimal("1")),
        ]

        orders = [order1, order2, order3, order4]
        sorted_orders = sort_orders_by_time_and_quantity(orders)

        assert sorted_orders[0].order_id == "order_3"
        assert sorted_orders[1].order_id == "order_2"
        assert sorted_orders[2].order_id == "order_4"
        assert sorted_orders[3].order_id == "order_1"
