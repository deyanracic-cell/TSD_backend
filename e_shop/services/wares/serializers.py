from datetime import date

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.fields import DecimalField
from rest_framework_dataclasses.serializers import DataclassSerializer

from e_shop.services.wares.dto import VatType, WareFrom1C

INVALID_VAT_ERROR_MESSAGE = "Получено неизвестное значение НДС"


class InvalidVatError(ValidationError):
    pass


def validate_vat_type(vat: VatType) -> VatType:
    """
    Правила валидации НДС в зависимости от даты (вступление в силу новых законов)
    """
    today = date.today()
    for rule in settings.VAT_RULES:
        if vat.value == rule["forbidden"]:
            if "before" in rule and today < rule["before"]:
                raise InvalidVatError(rule["message"])
            if "after_or_equal" in rule and today >= rule["after_or_equal"]:
                raise InvalidVatError(rule["message"])

    return vat


def normalize_vat(value):
    if value in (None, ""):
        return None

    if isinstance(value, VatType):
        return validate_vat_type(value)

    try:
        vat_type = VatType(value)
    except ValueError:
        raise InvalidVatError(f"{INVALID_VAT_ERROR_MESSAGE}: {value}")

    return validate_vat_type(vat_type)


class VatField(serializers.Field):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("allow_null", True)
        super().__init__(*args, **kwargs)

    def to_internal_value(self, data):
        return normalize_vat(data)

    def to_representation(self, value):
        if value is None:
            return None

        return value.value if isinstance(value, VatType) else value


class WareFrom1CSerializer(DataclassSerializer):
    mpp = DecimalField(max_digits=10, decimal_places=3)
    vat = VatField()

    class Meta:
        dataclass = WareFrom1C
