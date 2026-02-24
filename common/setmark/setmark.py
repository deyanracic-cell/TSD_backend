import datetime
import json
import logging

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import List

import requests

from .decorators import request_error_handler
from .exceptions import SetmarkException, SetmarkValidationError
from .helpers import datetime_to_unixtime

logger = logging.getLogger(__name__)


class ProductTypeHMS(str, Enum):
    """Типы маркируемых товаров в формате HMS 1С."""

    OTP = "OTP"  # АльтернативнаяТабачнаяПродукция
    TOBACCO = "TOBACCO"  # Табак
    SHOES = "SHOES"  # Обувь
    FOOTWEAR = "FOOTWEAR"  # Обувь новый код
    PERFUMERY = "PERFUMERY"  # ДухиИТуалетнаяВода
    PERFUMES = "PERFUMES"  # Духи новый код
    LP = "LP"  # ЛегкаяПромышленность
    LIGHT_INDUSTRY = "LIGHT_INDUSTRY"  # ЛегкаяПромышленность новый код
    TIRES = "TIRES"  # ШиныИПокрышки
    TYRES = "TYRES"  # ШиныИПокрышки новый код
    ELECTRONICS = "ELECTRONICS"  # фотокамеры
    PHOTO = "PHOTO"  # фотокамеры новый код
    MILK = "MILK"  # МолочнаяПродукция
    WATER = "WATER"  # УпакованнаяВода
    BICYCLE = "BICYCLE"  # Велосипеды
    BICYCLES = "BICYCLES"  # Велосипеды новый код
    SOFTDRINKS = "SOFTDRINKS"  # Соковая продукция и безалкогольные напитки
    WATER_AND_BEVERAGES = (
        "WATER_AND_BEVERAGES"  # Соковая продукция и безалкогольные напитки новый код
    )
    BIO = "BIO"  # БАД
    DIETARYSUP = "DIETARYSUP"  # БАД новый код
    ANTISEPTIC = "ANTISEPTIC"  # Антисептик
    DRAFT_BEER = "DRAFT_BEER"  # Разливное пиво новый код
    MEDICAL_DEVICES = "MEDICAL_DEVICES"  # Медицинские изделия новый код
    SEAFOOD = "SEAFOOD"  # Морепродукты (икра)
    CAVIAR = "CAVIAR"  # Морепродукты (икра) новый код
    DRAFT_CAVIAR = "DRAFT_CAVIAR"  # Фасованная икра
    PETFOOD = "PETFOOD"  # Корма для животных
    PET_FOOD = "PET_FOOD"  # Корма для животных новый код
    VEGETABLEOIL = "VEGETABLEOIL"  # Растительные масла
    OIL = "OIL"  # Растительные масла новый код
    CONSERVE = "CONSERVE"  # Консервы
    CANNED_FOOD = "CANNED_FOOD"  # Консервы новый код
    NONALCOHOLIC_BEER = "NONALCOHOLIC_BEER"  # Безалкогольное пиво новый код
    VETERINARY_DRUGS = "VETERINARY_DRUGS"  # Ветеринарные препараты новый код
    REHABILITATION_MEANS = (
        "REHABILITATION_MEANS"  # Технические средства реабилитации новый код
    )
    DRAFT_BEVERAGES = "DRAFT_BEVERAGES"  # Разливные безалкогольные напитки новый код
    COSMETICS_AND_HOUSEHOLD_CHEMICALS = "COSMETICS_AND_HOUSEHOLD_CHEMICALS"  # Парфюмерно-косметическая продукция и бытовая химия новый код
    GROCERIES = "GROCERIES"  # Бакалея новый код
    ENGINE_OIL = "ENGINE_OIL"  # Моторные масла новый код
    BUILDING_MATERIALS = "BUILDING_MATERIALS"  # Строительные материалы новый код
    SWEETS = "SWEETS"  # Сладости новый код
    SPORTS_NUTRITION = (
        "SPORTS_NUTRITION"  # Пищевая продукция для питания спортсменов новый код
    )
    CHILDREN = "CHILDREN"  # Товары для детей новый код


class ProductType(IntEnum):
    """Типы маркируемых товаров в сервисе СетМарк."""

    DEFAULT = 0  # неопределенный формат.
    ALCOHOL = 1  # Акцизный алкоголь
    TOBACCO = 2  # Табак
    SHOES = 3  # Обувь
    PERFUME = 4  # Парфюмерия
    LIGHT_INDUSTRIES = 5  # Легкая промышленность
    TIRES = 6  # 6 - Шины
    PHOTO = 7  # 7 - Фото
    MILK = 8  # 8 - Молоко
    WATER = 10  # Вода
    BICYCLE = 11  # Велосипеды
    WATER_AND_BEVERAGES = 12  # Напитки (газировка, соки)
    DIETARYSUP = 16  # БАДы
    ANTISEPTIC = 17  # Антисептик
    DRAFT_BEER = 18  # Разливное пиво
    MEDICAL_DEVICES = 20  # Медицинские изделия
    CAVIAR = 21  # Икра штучная
    DRAFT_CAVIAR = 22  # Икра фасованная
    PET_FOOD = 23  # Корм для животных
    OIL = 24  # Масло
    CANNED_FOOD = 25  # Консервы
    NONALCOHOLIC_BEER = 26  # Безалкогольное пиво
    VETERINARY_DRUGS = 27  # Ветеринарные препараты
    REHABILITATION_MEANS = 28  # Технические средства реабилитации
    DRAFT_BEVERAGES = 29  # Разливные безалкогольные напитки
    COSMETICS_AND_HOUSEHOLD_CHEMICALS = (
        34  # Парфюмерно-косметическая продукция и бытовая химия
    )
    GROCERIES = 35  # Бакалея
    ENGINE_OIL = 36  # Моторные масла
    BUILDING_MATERIALS = 44  # Строительные материалы
    SWEETS = 45  # Сладости
    SPORTS_NUTRITION = 46  # Пищевая продукция для питания спортсменов
    CHILDREN = 47  # Товары для детей

    @staticmethod
    def from_product_type_hms(product_type_hms: ProductTypeHMS) -> "ProductType":
        """Преобразует тип маркировки в формате HMS в тип маркировки СетМарк."""

        type = ProductType._get_type_map().get(product_type_hms, ProductType.DEFAULT)
        if type == ProductType.DEFAULT:
            raise SetmarkException(
                f"Невозможно сопоставить формат маркировки HMS c форматом сервиса СетМарк. Тип маркировки HMS: {product_type_hms}"
            )

        return type

    @staticmethod
    def _get_type_map() -> dict:
        return {
            ProductTypeHMS.OTP: ProductType.TOBACCO,
            ProductTypeHMS.TOBACCO: ProductType.TOBACCO,
            ProductTypeHMS.SHOES: ProductType.SHOES,
            ProductTypeHMS.FOOTWEAR: ProductType.SHOES,
            ProductTypeHMS.PERFUMERY: ProductType.PERFUME,
            ProductTypeHMS.PERFUMES: ProductType.PERFUME,
            ProductTypeHMS.LP: ProductType.LIGHT_INDUSTRIES,
            ProductTypeHMS.LIGHT_INDUSTRY: ProductType.LIGHT_INDUSTRIES,
            ProductTypeHMS.TIRES: ProductType.TIRES,
            ProductTypeHMS.TYRES: ProductType.TIRES,
            ProductTypeHMS.ELECTRONICS: ProductType.PHOTO,
            ProductTypeHMS.PHOTO: ProductType.PHOTO,
            ProductTypeHMS.MILK: ProductType.MILK,
            ProductTypeHMS.WATER: ProductType.WATER,
            ProductTypeHMS.BICYCLE: ProductType.BICYCLE,
            ProductTypeHMS.BICYCLES: ProductType.BICYCLE,
            ProductTypeHMS.SOFTDRINKS: ProductType.WATER_AND_BEVERAGES,
            ProductTypeHMS.WATER_AND_BEVERAGES: ProductType.WATER_AND_BEVERAGES,
            ProductTypeHMS.BIO: ProductType.DIETARYSUP,
            ProductTypeHMS.DIETARYSUP: ProductType.DIETARYSUP,
            ProductTypeHMS.ANTISEPTIC: ProductType.ANTISEPTIC,
            ProductTypeHMS.DRAFT_BEER: ProductType.DRAFT_BEER,
            ProductTypeHMS.MEDICAL_DEVICES: ProductType.MEDICAL_DEVICES,
            ProductTypeHMS.SEAFOOD: ProductType.CAVIAR,
            ProductTypeHMS.CAVIAR: ProductType.CAVIAR,
            ProductTypeHMS.DRAFT_CAVIAR: ProductType.DRAFT_CAVIAR,
            ProductTypeHMS.PETFOOD: ProductType.PET_FOOD,
            ProductTypeHMS.PET_FOOD: ProductType.PET_FOOD,
            ProductTypeHMS.VEGETABLEOIL: ProductType.OIL,
            ProductTypeHMS.OIL: ProductType.OIL,
            ProductTypeHMS.CONSERVE: ProductType.CANNED_FOOD,
            ProductTypeHMS.CANNED_FOOD: ProductType.CANNED_FOOD,
            ProductTypeHMS.NONALCOHOLIC_BEER: ProductType.NONALCOHOLIC_BEER,
            ProductTypeHMS.VETERINARY_DRUGS: ProductType.VETERINARY_DRUGS,
            ProductTypeHMS.REHABILITATION_MEANS: ProductType.REHABILITATION_MEANS,
            ProductTypeHMS.DRAFT_BEVERAGES: ProductType.DRAFT_BEVERAGES,
            ProductTypeHMS.COSMETICS_AND_HOUSEHOLD_CHEMICALS: ProductType.COSMETICS_AND_HOUSEHOLD_CHEMICALS,
            ProductTypeHMS.GROCERIES: ProductType.GROCERIES,
            ProductTypeHMS.ENGINE_OIL: ProductType.ENGINE_OIL,
            ProductTypeHMS.BUILDING_MATERIALS: ProductType.BUILDING_MATERIALS,
            ProductTypeHMS.SWEETS: ProductType.SWEETS,
            ProductTypeHMS.SPORTS_NUTRITION: ProductType.SPORTS_NUTRITION,
            ProductTypeHMS.CHILDREN: ProductType.CHILDREN,
        }


class OperationType(IntEnum):
    SALE = 0  # продажа товара
    RETURN = 1  # возврат товара


@dataclass
class MarkData:
    mark: str
    product_type: ProductType

    def to_setmark_dict(self) -> dict:
        return {"mark": self.mark, "productType": self.product_type}

    def __str__(self) -> str:
        return f"(mark={self.mark}, type={self.product_type})"


class SetmarkService:
    api_url = ""
    api_version = 1
    api_timeout = 10
    api_package_id = 101

    cashbox_id = ""
    shop_id = ""
    shop_inn = ""

    # Время жизни резерва марки в сервисе СетМарк в минутах.
    reserve_lifetime = 600

    def __init__(self, url, shop_id, shop_inn, cashbox_id) -> None:
        self.api_url = url
        self.shop_id = shop_id
        self.shop_inn = shop_inn
        self.cashbox_id = cashbox_id

    def mark_is_available_for_sale(self, mark_data: MarkData) -> bool:
        """Выполняет проверку марки на возможность продажи в сервисе СетМарк.

        Args:
            mark_data (MarkData): данные проверяемой марки (марка + тип маркировки).

        Returns:
            bool: True в случае успешной проверки марки для возможности продажи.
        """
        return self._get_status(mark_data, OperationType.SALE)

    def mark_is_available_for_return(self, mark_data: MarkData) -> bool:
        """Выполняет проверку возможности возврата марки в сервисе СетМарк.

        Args:
            mark_data (MarkData): данные макри, проверяемая марка и тип маркировки.

        Returns:
            bool: True в случае успешной проверки.
        """
        return self._get_status(mark_data, OperationType.RETURN)

    @request_error_handler
    def _get_status(self, mark_data: MarkData, operation_type: OperationType) -> bool:
        """Проверяет возможность продажи или возврата марки.

        Args:
            mark (str): проверяемая марка.
            product_type (ProductType): тип маркируемой продукции.
            operation_type (OperationType): тип операции (продажа или возврат).

        Raises:
            SetmarkValidationError: ошибка подключения к сервису или ошибка проверки марки.

        Returns:
            bool: True в случае успешной проверки марки.
        """
        method_url = f"{self.api_url}/cash/validate"
        data = {
            "id": self.api_package_id,
            "version": self.api_version,
            "shop": self.shop_id,
            "cash": self.cashbox_id,
            "operationType": operation_type,
            "productType": mark_data.product_type,
            "mark": mark_data.mark,
            "barcode": "",
            "strictCheck": True,
            "inn": self.shop_inn,
        }
        logger.debug("Запрос в СетМарк: " + json.dumps(data))

        response_data = requests.post(
            method_url, json=data, timeout=self.api_timeout
        ).json()
        if not self._is_success_response(response_data):
            raise SetmarkValidationError(
                f"Ошибка проверки марки ({mark_data}): {response_data['message']}"
            )

        return True

    @request_error_handler
    def add_reserve_mark(self, order_num: str, mark_data: MarkData):
        """Добавляет марку в резерв по заказу.

        Args:
            order_num (str): номер заказа для которого резервируется марка.
            mark (str): резервируемая марка
            product_type (ProductType): тип товара резеврируемой марки
        """

        method_url = f"{self.api_url}/external/reserve"
        expair_date = datetime.datetime.now() + datetime.timedelta(
            minutes=self.reserve_lifetime
        )

        reserve_data = {
            "id": self.api_package_id,
            "version": self.api_version,
            "shop": self.shop_id,
            "orderNumber": order_num,
            "tillDate": datetime_to_unixtime(expair_date),
            "data": [
                {"mark": mark_data.mark, "productType": mark_data.product_type},
            ],
        }
        logger.debug("Запрос в СетМарк: " + json.dumps(reserve_data))

        response_data = requests.post(
            method_url, json=reserve_data, timeout=self.api_timeout
        ).json()
        if not self._is_success_response(response_data):
            raise SetmarkException(
                f"Ошибка добавления марки {mark_data} в резерв по заказу {order_num}: {self._get_response_message(response_data)}"
            )

        return True

    @request_error_handler
    def set_reserve_mark(self, order_num: str, marks: List[MarkData]) -> bool:
        """Перезаписывает резерв марок по заказу.

        Args:
            order_num (str): номер заказа.
            marks (List[MarkData]): список данных марок.

        Raises:
            SetmarkException: общее исключение для всех ошибок установки резерва.

        Returns:
            bool: при успешной установке резерва возвращается True.
        """
        method_url = f"{self.api_url}/external/reserve"
        expair_date = datetime.datetime.now() + datetime.timedelta(
            minutes=self.reserve_lifetime
        )

        reserve_data = {
            "id": self.api_package_id,
            "version": self.api_version,
            "orderNumber": order_num,
            "tillDate": datetime_to_unixtime(expair_date),
            "data": [item.to_setmark_dict() for item in marks],
        }

        response_data = requests.put(
            method_url, json=reserve_data, timeout=self.api_timeout
        ).json()
        if not self._is_success_response(response_data):
            raise SetmarkException(
                f"Ошибка установки резерва марок по заказу {order_num}: {self._get_response_message(response_data)}"
            )

        return True

    @request_error_handler
    def remove_reserve_by_order_num(self, order_num: str) -> bool:
        """Снимает все марки с резерва по номеру заказа.

        Args:
            order_num (str): номен заказа по которому требуется снять резерв марок.

        Raises:
            SetmarkException: ошибка снятия с резерва.

        Returns:
            bool: при успешном снятии резерва возвращается True.
        """
        method_url = f"{self.api_url}/external/cancel_reserve"
        data = {
            "id": self.api_package_id,
            "version": self.api_version,
            "orderNumber": order_num,
        }

        response_data = requests.post(
            method_url, json=data, timeout=self.api_timeout
        ).json()
        if not self._is_success_response(response_data):
            raise SetmarkException(
                f"Ошибка снятия резерва марок по заказу {order_num}: {self._get_response_message(response_data)}"
            )

        return True

    def confirm_sale_reserve(self, marks: List[MarkData]) -> bool:
        """Подтверждение продажи марок из резерва.

        Args:
            marks (List[MarkData]): список проданных марок.

        Raises:
            SetmarkException: ошибка подтверждения продажи марок.

        Returns:
            bool: True при успешном снятии резерва.
        """
        self._confirm_change_reserv(marks, OperationType.SALE)

        return True

    def confirm_return_reserve(self, marks: List[MarkData]) -> bool:
        """Подтверждение продажи марок из резерва.

        Args:
            marks (List[MarkData]): список проданных марок.

        Raises:
            SetmarkException: ошибка подтверждения продажи марок.

        Returns:
            bool: True при успешном снятии резерва.
        """
        self._confirm_change_reserv(marks, OperationType.RETURN)

        return True

    @request_error_handler
    def _confirm_change_reserv(
        self, marks: List[MarkData], operation_type: OperationType
    ) -> bool:
        """Подтверждение изменения статуса марок в связи с их продажей или возвратом.

        Args:
            marks (List[MarkData]): список марок для смены статуса.
            operation_type (OperationType): причина смены статуса (продажа или возврат).

        Raises:
            SetmarkException: ошибка смены статуса марки.

        Returns:
            bool: True в случае успеха.
        """
        method_url = f"{self.api_url}/external/save"
        data = {
            "id": self.api_package_id,
            "version": self.api_version,
            "inn": self.shop_inn,
            "shop": int(self.shop_id),
            "cash": str(self.cashbox_id),
            "operationType": operation_type,
            "checkNumber": "0.0",  # - номер смены.чека
            "data": [item.to_setmark_dict() for item in marks],
        }

        response_data = requests.post(
            method_url, json=data, timeout=self.api_timeout
        ).json()
        if not self._is_success_response(response_data):
            raise SetmarkException(
                f"Ошибка изменения статуса резерва марок: {self._get_response_message(response_data)}"
            )

        return True

    @request_error_handler
    def confirm_sale_reserve_by_order(self, order_num: str):
        """Подтверждает продажу всех зарезервированных марок по указанному заказу.

        Args:
            order_num (str): номер заказа к которому привязан резерв.

        Raises:
            SetmarkException: ошибка фиксации снятия резерва через продажу

        Returns:
            bool: в случае успешного выполнения возвращается True.
        """
        method_url = f"{self.api_url}/external/save"
        data = {
            "id": self.api_package_id,
            "version": self.api_version,
            "inn": self.shop_inn,
            "shop": int(self.shop_id),
            "cash": str(self.cashbox_id),
            "operationType": OperationType.SALE,
            "checkNumber": "0.0",  # - номер смены.чека
            "orderNumbers": [order_num],
        }

        response_data = requests.post(
            method_url, json=data, timeout=self.api_timeout
        ).json()
        if not self._is_success_response(response_data):
            raise SetmarkException(
                f"Ошибка подтверждения продажи марок по заказу {order_num}: {self._get_response_message(response_data)}"
            )

        return True

    def _is_success_response(self, response: dict):
        # В разных методах АПИ разные поля отвечают за признак успешного выполнения.
        logger.debug("Ответ СетМарк: " + json.dumps(response))
        return (
            bool(response.get("result", False))
            or bool(response.get("success", False))
            or response.get("errorCode", 1) == 0
        )

    def _get_response_message(self, response: dict):
        return response.get("message", "")
