import json
import logging

from types import SimpleNamespace

import pytest

from rest_framework.exceptions import ValidationError

from e_shop.services.wares.wares_loader_service import WaresLoaderService


def _make_record(payload: dict) -> SimpleNamespace:
    return SimpleNamespace(
        topic="wares-topic",
        partition=0,
        offset=0,
        key="ware-key",
        value=json.dumps(payload),
    )


def test_handle_record_logs_invalid_vat_error(monkeypatch, caplog):
    service = WaresLoaderService.__new__(WaresLoaderService)

    class FakeSerializer:
        def __init__(self, data):
            raise AssertionError(
                "Serializer should not be instantiated for invalid VAT"
            )

    monkeypatch.setattr(
        "e_shop.services.wares.wares_loader_service.WareFrom1CSerializer",
        FakeSerializer,
    )

    record = _make_record({"code": "123", "vat": "invalid"})
    caplog.set_level(logging.ERROR)

    result = service._handle_record(record)

    assert result is None
    assert "некорректного НДС" in caplog.text


def test_handle_record_reraises_validation_error(monkeypatch):
    service = WaresLoaderService.__new__(WaresLoaderService)

    class FakeSerializer:
        def __init__(self, data):
            self.data = data
            self.validated_data = None

        def is_valid(self, raise_exception=False):
            raise ValidationError("other validation problem")

    monkeypatch.setattr(
        "e_shop.services.wares.wares_loader_service.WareFrom1CSerializer",
        FakeSerializer,
    )

    record = _make_record({"code": "123", "vat": "no"})

    with pytest.raises(ValidationError):
        service._handle_record(record)


def test_handle_record_invalid_vat_returns_none_and_logs(monkeypatch, caplog):
    service = WaresLoaderService.__new__(WaresLoaderService)

    class FakeSerializer:
        def __init__(self, data):
            raise AssertionError("Serializer must not be called when VAT is invalid")

    monkeypatch.setattr(
        "e_shop.services.wares.wares_loader_service.WareFrom1CSerializer",
        FakeSerializer,
    )

    record = _make_record({"code": "123", "vat": "bad_vat"})
    caplog.set_level(logging.ERROR)

    result = service._handle_record(record)

    assert result is None
    assert "некорректного НДС" in caplog.text
