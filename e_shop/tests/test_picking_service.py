import pytest
from decimal import Decimal

from e_shop.exceptions import EShopException
from e_shop.models import Box, Order, OrderBox, OrderWare, Picking, Ware
from e_shop.services.picking_service import (
    check_parallel_picking_for_order,
    is_valid_order_ware_status,
    validate_ware_for_picking,
    validate_ware_price,
)


def test_is_valid_order_ware_status():
    for status_code, status_title in OrderWare.status_choice:
        assert is_valid_order_ware_status(status_code) is True

    # assert is_valid_order_ware_status(None) is False
    # assert is_valid_order_ware_status("") is False
    assert is_valid_order_ware_status(100) is False


@pytest.fixture
def order_without_pickings():
    """Заказ без "запущенных" отборок."""
    return Order()


@pytest.fixture
def order_with_pickings():
    """Заказ для которого существут одна отборка."""
    order = Order()
    order.boxes.append(OrderBox(box=Box(), picking=Picking()))
    return order


def test_check_parallel_picking_enabled(order_without_pickings, order_with_pickings):
    """Параллельная отборка включена."""
    with pytest.MonkeyPatch.context() as m:
        m.setattr(
            "e_shop.services.picking_service.config.ESHOP_PARALLEL_PICKING_ENABLE", True
        )
        assert check_parallel_picking_for_order(order_without_pickings) is None
        assert check_parallel_picking_for_order(order_with_pickings) is None


def test_check_parallel_picking_disabled(order_without_pickings, order_with_pickings):
    """Параллельная отборка отключена."""
    with pytest.MonkeyPatch.context() as m:
        m.setattr(
            "e_shop.services.picking_service.config.ESHOP_PARALLEL_PICKING_ENABLE",
            False,
        )
        assert check_parallel_picking_for_order(order_without_pickings) is None

        with pytest.raises(EShopException) as exc_info:
            check_parallel_picking_for_order(order_with_pickings)
            assert "Параллельная отборка запрещена!" in str(exc_info.value)


def test_validate_ware_price_with_zero_price():
    """Проверка валидации товара с нулевой ценой."""
    ware = Ware(code="TEST001", name="Тестовый товар")
    order_ware_with_zero_price = OrderWare(ware=ware, price=Decimal("0.0"))

    with pytest.raises(EShopException) as exc_info:
        validate_ware_price(order_ware_with_zero_price)

    assert (
        str(exc_info.value.message)
        == "Цена товара 0 руб. или меньше, пробейте другой товар или проверьте корректность штрихкода"
    )


def test_validate_ware_price_with_valid_price():
    """Проверка валидации товара с корректной ценой."""
    ware = Ware(code="TEST002", name="Тестовый товар 2")
    order_ware_with_valid_price = OrderWare(ware=ware, price=Decimal("100.50"))

    # Не должно быть исключения
    assert validate_ware_price(order_ware_with_valid_price) is None


def test_validate_ware_for_picking_rejects_deleted_ware():
    order = Order(self_delivery=True)
    ware = Ware(code="TEST003", name="Удаленный товар", is_deleted=True)

    with pytest.raises(EShopException) as exc_info:
        validate_ware_for_picking(order, ware)

    assert "удален" in str(exc_info.value.message)


def test_validate_ware_for_picking_rejects_sales_restriction_for_delivery():
    order = Order(self_delivery=False)
    ware = Ware(code="TEST004", name="Товар 18+", sales_restriction_18=True)

    with pytest.raises(EShopException) as exc_info:
        validate_ware_for_picking(order, ware)

    assert "18+" in str(exc_info.value.message)


def test_validate_ware_for_picking_allows_sales_restriction_for_self_delivery():
    order = Order(self_delivery=True)
    ware = Ware(code="TEST005", name="Товар 18+", sales_restriction_18=True)

    assert validate_ware_for_picking(order, ware) is None
