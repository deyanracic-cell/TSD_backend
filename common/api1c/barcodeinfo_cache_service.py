import logging

import requests

from django.core.cache import cache
from requests.auth import HTTPBasicAuth

from common.api1c.utils import (
    encode_barcode_to_base64_for_1c,
    is_barcode_need_encode_in_base64,
)
from nevada.settings import C1_HTTP_HEADERS, C1_ROOT_URL, LOGIN_PASSWORD_1C

logger = logging.getLogger(__name__)


class BarcodeInfoCacheService:
    url_template = f"{C1_ROOT_URL}/barcodeinfo/"
    headers = C1_HTTP_HEADERS
    timeout = 5
    auth = HTTPBasicAuth(*LOGIN_PASSWORD_1C.split(":"))
    cache_timeout = 3600
    retry_attempts = 3

    @staticmethod
    def get(barcode: str) -> dict:
        barcode = barcode.strip()

        # Кэширование
        cache_key = f"barcodeinfo_{barcode}"
        cached_result = cache.get(cache_key)
        if cached_result:
            logger.debug(f"Данные штрихкода {barcode} загружены из кэша.")
            return cached_result

        url = BarcodeInfoCacheService.url_template + barcode

        # Кодируем штрихкод при необходимости
        params = {}
        if is_barcode_need_encode_in_base64(barcode):
            params["type"] = "base64"
            encoded_barcode = encode_barcode_to_base64_for_1c(barcode)
            url = BarcodeInfoCacheService.url_template + encoded_barcode

        logger.debug(f"Запрос данных штрихкода ({barcode}) из 1с: {url}")

        last_exc: requests.RequestException
        for attempt in range(1, BarcodeInfoCacheService.retry_attempts + 1):
            try:
                response = requests.get(
                    url,
                    auth=BarcodeInfoCacheService.auth,
                    headers=BarcodeInfoCacheService.headers,
                    timeout=BarcodeInfoCacheService.timeout,
                    params=params,
                )
                response.raise_for_status()

                response_data: dict = response.json()
                cache.set(
                    cache_key,
                    response_data,
                    timeout=BarcodeInfoCacheService.cache_timeout,
                )

                return response_data
            except requests.RequestException as exc:
                last_exc = exc
                logger.warning(
                    "Ошибка запроса в 1С за данными штрихкода (%s), попытка %s/%s: %s",
                    barcode,
                    attempt,
                    BarcodeInfoCacheService.retry_attempts,
                    exc,
                )

        logger.error(
            "Не удалось получить данные штрихкода (%s) из 1С после %s попыток: %s",
            barcode,
            BarcodeInfoCacheService.retry_attempts,
            last_exc,
        )
        raise last_exc
