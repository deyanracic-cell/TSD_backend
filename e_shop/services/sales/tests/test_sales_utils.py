from datetime import datetime
from decimal import Decimal

import pytest

from django.utils import timezone

from e_shop.services.sales.operational_sales_service import OperationalSalesService
from e_shop.services.sales.utils import get_half_hour_period


def test_get_half_hour_period():
    tz = timezone.get_current_timezone()

    # Тест с датой в середине получаса
    input_date = datetime(2023, 11, 14, 12, 15, 0, tzinfo=tz)
    period_start, period_end = get_half_hour_period(input_date)
    assert period_start == datetime(2023, 11, 14, 12, 0, 0, tzinfo=tz)
    assert period_end == datetime(2023, 11, 14, 12, 30, 0, tzinfo=tz)

    # Тест с началом получаса
    input_date = datetime(2023, 11, 14, 12, 0, 0, tzinfo=tz)
    period_start, period_end = get_half_hour_period(input_date)
    assert period_start == datetime(2023, 11, 14, 12, 0, 0, tzinfo=tz)
    assert period_end == datetime(2023, 11, 14, 12, 30, 0, tzinfo=tz)

    # Тест с концом получаса
    input_date = datetime(2023, 11, 14, 12, 30, 0, tzinfo=tz)
    period_start, period_end = get_half_hour_period(input_date)
    assert period_start == datetime(2023, 11, 14, 12, 30, 0, tzinfo=tz)
    assert period_end == datetime(2023, 11, 14, 13, 0, 0, tzinfo=tz)

    # Тест с произвольной датой
    input_date = datetime(2023, 11, 14, 14, 45, 0, tzinfo=tz)
    period_start, period_end = get_half_hour_period(input_date)
    assert period_start == datetime(2023, 11, 14, 14, 30, 0, tzinfo=tz)
    assert period_end == datetime(2023, 11, 14, 15, 0, 0, tzinfo=tz)

    # Тест с датой в середине получаса без таймзоны
    input_date = datetime(2023, 11, 14, 12, 15, 0)
    period_start, period_end = get_half_hour_period(input_date)
    assert period_start == datetime(2023, 11, 14, 12, 0, 0)
    assert period_end == datetime(2023, 11, 14, 12, 30, 0)


@pytest.mark.parametrize(
    "positions, expected_result",
    [
        (
            [
                {"id": "123", "quantity": 5, "total": 100.0},
                {"id": "456", "quantity": 3, "total": 50.0},
                {"id": "123", "quantity": 2, "total": 40.0},
            ],
            {
                "123": {"quantity": Decimal("7.000"), "total": Decimal("140.00")},
                "456": {"quantity": Decimal("3.000"), "total": Decimal("50.00")},
            },
        ),
    ],
)
def test_sum_by_positions(positions, expected_result):
    result = OperationalSalesService.sum_by_cheques_positions(positions)
    assert result == expected_result
