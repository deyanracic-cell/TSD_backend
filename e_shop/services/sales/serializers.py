from django.utils import timezone
from rest_framework.serializers import DateTimeField
from rest_framework_dataclasses.serializers import DataclassSerializer

from e_shop.services.sales.dto import SalesPeriod


class SalesPeriodSerializer(DataclassSerializer):
    start = DateTimeField(default_timezone=timezone.get_current_timezone())
    end = DateTimeField(default_timezone=timezone.get_current_timezone())

    class Meta:
        dataclass = SalesPeriod
