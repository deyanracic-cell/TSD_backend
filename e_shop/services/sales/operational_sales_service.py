from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from itertools import chain
from typing import Dict, List

from kafka import KafkaProducer

from e_shop.models import CashboxTypes, OrderCheque
from e_shop.services.kafka_publisher_service import KafkaPublisherService
from e_shop.services.sales.dto import Product, SalesPeriod
from e_shop.services.sales.serializers import SalesPeriodSerializer
from e_shop.services.sales.utils import get_half_hour_period
from nevada.settings import SHOP_CODE


class OperationalSalesService:
    """Сервис для извлечения данных об оперативных продажах."""

    @staticmethod
    def get_sales(date: datetime) -> SalesPeriod:
        """
        Получает данные о оперативных продажах за период в который входит переданная дата.

        Args:
            date (datetime): Дата и время, для которых нужно получить данные о продажах.

        Returns:
            SalesPeriod: Объект, содержащий информацию о продажах в заданный период.
        """
        start_date, end_date = get_half_hour_period(date)

        allowed_types = (CashboxTypes.KOMTET,)
        cheques_in_period: List[OrderCheque] = OrderCheque.objects(
            date__gte=start_date,
            date__lt=end_date,
            type__in=allowed_types,
        )

        positions = [cheque.data["body"]["positions"] for cheque in cheques_in_period]
        positions = list(chain.from_iterable(positions))
        positions_by_code = OperationalSalesService.sum_by_cheques_positions(positions)

        products = [
            Product(code, data["quantity"], data["total"])
            for code, data in positions_by_code.items()
        ]

        sales = SalesPeriod(
            shop=SHOP_CODE,
            start=start_date,
            end=end_date,
            products=products,
        )

        return sales

    @staticmethod
    def sum_by_cheques_positions(positions: List[Dict]) -> Dict:
        """
        Суммирует количество и общую стоимость по каждой позиции товара в чеке.

        Parameters:
        - positions (List[Dict]): Список словарей с информацией о каждой позиции чека.

        Returns:
        - Dict: Словарь, где ключи - идентификаторы товаров, значения - словари с суммированным количеством и общей стоимостью.

        Example:
        >>> positions = [
        ...     {"id": "123", "quantity": 5, "total": 100.0},
        ...     {"id": "456", "quantity": 3, "total": 50.0},
        ...     {"id": "123", "quantity": 2, "total": 40.0},
        ... ]
        >>> sum_by_positions(positions)
        {'123': {'quantity': Decimal('7.000'), 'total': Decimal('140.00')},
        '456': {'quantity': Decimal('3.000'), 'total': Decimal('50.00')}}
        """
        product_totals: Dict = defaultdict(
            lambda: {"quantity": Decimal("0.000"), "total": Decimal("0.00")}
        )

        for item in positions:
            product_id = item["id"]
            quantity = item["quantity"]
            total = item["total"]

            product_totals[product_id]["quantity"] += Decimal(f"{quantity:.3f}")
            product_totals[product_id]["total"] += Decimal(f"{total:.2f}")

        return dict(product_totals)


class OperationalSalesSenderService:
    """Сервис отправки оперативных продаж в Кафку."""

    _topic: str
    _producer: KafkaProducer
    _publisher: KafkaPublisherService

    def __init__(self, topic: str, producer: KafkaProducer) -> None:
        self._topic = topic
        self._producer = producer
        self._publisher = KafkaPublisherService(self._producer)

    def send(self, sales: SalesPeriod) -> None:
        key = ";".join(
            (
                sales.shop,
                sales.start.isoformat(),
                sales.end.isoformat(),
            )
        )
        serializer = SalesPeriodSerializer(instance=sales)
        self._publisher.send(self._topic, key, serializer.data)
