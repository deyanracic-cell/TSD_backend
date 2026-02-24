from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, List, Optional


class Cashbox(ABC):
    """
    Общий интерфейс взаимодействия с кассами.
    """

    @abstractmethod
    def create_document(
        self,
        id: str,
        positions: list[CashboxPosition],
        client: Optional[CashboxClient] = None,
        company: Optional[CashboxCompany] = None,
    ) -> CashboxDocument:
        """Создать в кассовом сервисе документ (предварительный чек/заказ) с указанными товарами."""
        pass

    @abstractmethod
    def update_document(
        self,
        order_id: str,
        document_id: str,
        position: List[CashboxPosition],
        client: Optional[CashboxClient] = None,
        company: Optional[CashboxCompany] = None,
    ) -> CashboxDocument:
        """Обновляет предварительный чек/заказ в кассовом сервисе"""
        pass

    @abstractmethod
    def get_document(self, id: str) -> dict:
        """Получить данные кассового документа по его идентификатору."""
        pass

    @abstractmethod
    def get_cheque_by_document_id(self, id: str) -> CashboxDocument:
        """Получить данные чека по номеру кассового документа."""
        pass

    @abstractmethod
    def create_sell_return_cheque(
        self,
        id: str,
        positions: List[CashboxPosition],
        payments: List[CashboxChequePayment],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> Any:
        """Создать чек возврата"""
        pass


@dataclass
class CashboxPositionMark:
    mark: str
    quantity: Decimal


@dataclass
class CashboxPosition:
    code: str
    name: str
    barcode: str

    # Единица измерения
    measure: str

    # Количество единиц
    quantity: Decimal

    # Цена за единицу
    price: Decimal

    # Тип налога
    vat: str

    # Список марок товара
    marks: list[CashboxPositionMark]

    # Признак сахоросодержащего товара.
    sugar_containing: bool = False

    @property
    def total(self) -> Decimal:
        """Общая стоимость позиции"""
        return self.quantity * self.price


@dataclass
class CashboxClient:
    """Данные покупателя для чека."""

    email: str
    phone: str
    name: str
    address: str


@dataclass
class CashboxCompany:
    """Основные данные компании."""

    name: str
    inn: str
    payment_address: str
    place_address: str


@dataclass
class CashboxDocument:
    """Данные документа созданного в кассовом сервисе."""

    id: str
    type: str
    data: dict


@dataclass
class CashboxChequePayment:
    sum: Decimal
    type: str


class CashboxSellReturnCheque(ABC):
    """Интерфейс для кассового сервиса, поддерживающего возврат."""

    @abstractmethod
    def create_sell_return_cheque(
        self,
        id: str,
        positions: List[CashboxPosition],
        payments: List[CashboxChequePayment],
        client: CashboxClient,
        company: CashboxCompany,
    ) -> Any:
        """Создать возвратный чек."""
        raise NotImplementedError("Создание возвратного чека не реализовано.")
