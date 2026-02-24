import pytest

from django.utils import timezone

from e_shop.constants.orders import DEFAULT_TIME_SLOT
from e_shop.models import Order, TimeSlot
from e_shop.order_returns.services.order_return_service import OrderReturnService


@pytest.fixture
def mock_order():
    # Создаем мок заказа
    order = Order()
    # Устанавливаем дату создания заказа на два дня назад
    order.time_slot = TimeSlot(
        start=timezone.now() - timezone.timedelta(days=2),
        end=timezone.now() - timezone.timedelta(days=2) + DEFAULT_TIME_SLOT,
    )
    return order


class TestOrderReturnService:
    def test__is_returnable_order_returns_true_within_limit(self, mock_order):
        with pytest.MonkeyPatch.context() as m:
            m.setattr(
                "e_shop.order_returns.services.order_return_service.config.ESHOP_ORDER_RETURN_DAYS_LIMIT",
                7,
            )
            assert OrderReturnService._is_returnable_order(mock_order)

    def test__is_returnable_order_returns_false_past_limit(self, mock_order):
        with pytest.MonkeyPatch.context() as m:
            m.setattr(
                "e_shop.order_returns.services.order_return_service.config.ESHOP_ORDER_RETURN_DAYS_LIMIT",
                7,
            )
            mock_order.time_slot.start = timezone.now() - timezone.timedelta(days=14)
            assert not OrderReturnService._is_returnable_order(mock_order)

    def test__is_returnable_order_returns_true_for_order_created_today(
        self, mock_order
    ):
        with pytest.MonkeyPatch.context() as m:
            m.setattr(
                "e_shop.order_returns.services.order_return_service.config.ESHOP_ORDER_RETURN_DAYS_LIMIT",
                7,
            )

            mock_order.time_slot.start = timezone.now()
            assert OrderReturnService._is_returnable_order(mock_order)

    def test__is_returnable_order_returns_true_for_order_created_yesterday(
        self, mock_order
    ):
        with pytest.MonkeyPatch.context() as m:
            m.setattr(
                "e_shop.order_returns.services.order_return_service.config.ESHOP_ORDER_RETURN_DAYS_LIMIT",
                7,
            )

            mock_order.time_slot.start = timezone.now() - timezone.timedelta(days=1)
            assert OrderReturnService._is_returnable_order(mock_order)
