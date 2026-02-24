import logging

from rest_framework import viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import AllowAny

from service_1c.api_1c import API1CService

logger = logging.getLogger(__name__)


class Service1cAuthViewSet(viewsets.ViewSet, API1CService):
    """Базовый класс для работы с 1с"""

    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME
