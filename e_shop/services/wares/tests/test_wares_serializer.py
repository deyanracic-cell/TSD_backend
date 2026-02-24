from datetime import date
from unittest.mock import patch

import pytest
from rest_framework.exceptions import ValidationError

from e_shop.services.wares.dto import VatType
from e_shop.services.wares.serializers import InvalidVatError
from e_shop.services.wares.serializers import (
    WareFrom1CSerializer,
)
from e_shop.services.wares.serializers import normalize_vat


@pytest.fixture
def mock_vat_rules():
    # Фикстура для настройки правил НДС с датой отсечения 2026-01-01
    with patch(
        "e_shop.services.wares.serializers.settings.VAT_RULES",
        [
            {
                "forbidden": "22",
                "before": date(2026, 1, 1),
                "message": "VAT 22% is not allowed before 2026-01-01 due to upcoming tax law changes.",
            },
            {
                "forbidden": "20",
                "after_or_equal": date(2026, 1, 1),
                "message": "VAT 20% is not allowed after 2026-01-01 due to new tax law.",
            },
        ],
    ):
        yield


# Тест: корректная нормализация разрешённых значений
@patch("e_shop.services.wares.serializers.date")
def test_normalize_vat_valid_before_cutoff(mock_date, mock_vat_rules):
    mock_date.today.return_value = date(2025, 6, 15)  # До 2026-01-01

    assert normalize_vat(VatType.VAT_20) == VatType.VAT_20
    assert normalize_vat("10") == VatType.VAT_10
    assert normalize_vat(None) is None
    assert normalize_vat("") is None


@patch("e_shop.services.wares.serializers.date")
def test_normalize_vat_valid_after_cutoff(mock_date, mock_vat_rules):
    mock_date.today.return_value = date(2026, 3, 1)  # После 2026-01-01

    assert normalize_vat(VatType.VAT_22) == VatType.VAT_22
    assert normalize_vat("10") == VatType.VAT_10


# Тест: ошибка при использовании VAT_22 до 2026-01-01
@patch("e_shop.services.wares.serializers.date")
def test_normalize_vat_vat22_forbidden_before_2026(mock_date, mock_vat_rules):
    mock_date.today.return_value = date(2025, 12, 31)

    with pytest.raises(InvalidVatError) as exc_info:
        normalize_vat(VatType.VAT_22)
    assert "VAT 22% is not allowed before 2026-01-01" in str(exc_info.value)


# Тест: ошибка при использовании VAT_20 после 2026-01-01
@patch("e_shop.services.wares.serializers.date")
def test_normalize_vat_vat20_forbidden_after_2026(mock_date, mock_vat_rules):
    mock_date.today.return_value = date(2026, 1, 1)

    with pytest.raises(InvalidVatError) as exc_info:
        normalize_vat(VatType.VAT_20)
    assert "VAT 20% is not allowed after 2026-01-01" in str(exc_info.value)


# Тест: ошибка при неверном формате значения
def test_normalize_vat_invalid_value():
    with pytest.raises(InvalidVatError) as exc_info:
        normalize_vat("999")
    assert "Получено неизвестное значение НДС" in str(exc_info.value)


# Тест: корректная работа с разными типами входных данных
@patch("e_shop.services.wares.serializers.date")
def test_normalize_vat_input_types(mock_date, mock_vat_rules):
    mock_date.today.return_value = date(2025, 6, 15)

    assert normalize_vat("20") == VatType.VAT_20
    assert normalize_vat(VatType.VAT_10) == VatType.VAT_10

    # Проверка, что пустые значения обрабатываются правильно
    assert normalize_vat(None) is None
    assert normalize_vat("") is None


def test_normalize_vat_allows_empty_values():
    assert normalize_vat(None) is None
    assert normalize_vat("") is None


def test_normalize_vat_raises_invalid_vat_error():
    with pytest.raises(InvalidVatError) as excinfo:
        normalize_vat("unknown")

    assert "unknown" in str(excinfo.value)


def test_ware_from_1c_serializer_valid_data():
    serializer = WareFrom1CSerializer(
        data={
            "guid": "guid-1",
            "code": "code-1",
            "name": "Test Ware",
            "waresClass": "class-a",
            "quantity": 10,
            "weightbarcode": False,
            "unit": {"ratio": 1, "name": "шт", "main": "шт"},
            "alcohol": False,
            "compoundAlcohol": False,
            "isMercury": False,
            "markedProductionType": {"code": "111", "name": "Маркировка"},
            "mpp": "123.456",
            "plu": 100,
            "images": ["http://image/1.jpg"],
            "barcodes": [
                {"unit": "шт", "mainUnit": True, "barcode": "1234567890123"},
            ],
            "sugarContaining": True,
            "vat": VatType.VAT_10.value,
            "segment": "Segment",
            "segmentID": "seg-1",
            "producerName": "Producer",
        }
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data.vat == VatType.VAT_10


def test_ware_from_1c_serializer_invalid_vat():
    serializer = WareFrom1CSerializer(
        data={
            "guid": "guid-1",
            "code": "code-1",
            "name": "Test Ware",
            "waresClass": "class-a",
            "quantity": 10,
            "weightbarcode": False,
            "unit": {"ratio": 1, "name": "шт", "main": "шт"},
            "alcohol": False,
            "compoundAlcohol": False,
            "isMercury": False,
            "markedProductionType": {"code": "111", "name": "Маркировка"},
            "mpp": "123.456",
            "plu": 100,
            "images": ["http://image/1.jpg"],
            "barcodes": [
                {"unit": "шт", "mainUnit": True, "barcode": "1234567890123"},
            ],
            "sugarContaining": True,
            "vat": "invalid",
            "segment": "Segment",
            "segmentID": "seg-1",
            "producerName": "Producer",
        }
    )

    with pytest.raises(ValidationError):
        serializer.is_valid(raise_exception=True)


def test_ware_from_1c_serializer_accepts_flags():
    serializer = WareFrom1CSerializer(
        data={
            "guid": "guid-1",
            "code": "code-1",
            "name": "Test Ware",
            "waresClass": "class-a",
            "quantity": 10,
            "weightbarcode": False,
            "unit": {"ratio": 1, "name": "шт", "main": "шт"},
            "alcohol": False,
            "compoundAlcohol": False,
            "isMercury": False,
            "markedProductionType": {"code": "111", "name": "Маркировка"},
            "mpp": "123.456",
            "plu": 100,
            "images": ["http://image/1.jpg"],
            "barcodes": [
                {"unit": "шт", "mainUnit": True, "barcode": "1234567890123"},
            ],
            "sugarContaining": True,
            "vat": VatType.VAT_10.value,
            "segment": "Segment",
            "segmentID": "seg-1",
            "producerName": "Producer",
            "isDeleted": True,
            "salesRestriction18": True,
        }
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data.isDeleted is True
    assert serializer.validated_data.salesRestriction18 is True
