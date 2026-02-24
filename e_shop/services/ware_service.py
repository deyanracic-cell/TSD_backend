import logging

from typing import Optional

from constance import config

from common.api1c.barcodeinfo_cache_service import BarcodeInfoCacheService
from common.helpers import get_first_or_none
from e_shop.api_1c import API1CESHOP
from e_shop.exceptions import ErrorMessages, EShopException
from e_shop.models import SiteInfo, Ware

logger = logging.getLogger(__name__)


def update_or_create_ware(ware_code: str, barcode: str = "") -> Optional[Ware]:
    """Обновляет или создает запись о товаре в базе данных на основе данных о балансе полученных от API1CESHOP.

    Args:
        ware_code (str): Код товара.
        barcode (str): штрихкода добавляемого товара.

    Returns:
        Ware or None: Объект товара, созданный или обновленный в базе данных, или None, если данные о балансе отсутствуют.
    """

    try:
        # Запрашиваем данные "баланса услуги" по аналогии с обычным товаром отборки.
        ware_balance_data = API1CESHOP.get_product_info({"data": [{"code": ware_code}]})
        ware_balance_data = get_first_or_none(ware_balance_data)
    except KeyError:
        raise EShopException(code=ErrorMessages.ERROR_GET_PRODUCT_INFO)

    if ware_balance_data.get("code") != ware_code:
        # иногда 1с отдаёт не правильный товар
        raise EShopException(code=ErrorMessages.ERROR_GET_PRODUCT_INFO)

    if not ware_balance_data:
        logger.error(f"Отсутствуют данные о балансе товара (код: {ware_code}).")
        return None

    # Установка мест продажи товара по данным ответа 1С.
    ware_site_info = _update_ware_sites(ware_balance_data.get("site", []))

    barcode_info = BarcodeInfoCacheService.get(ware_code)

    # Обновляем данные услуги в таблице товаров.
    ware = Ware.objects.create_or_update(
        code=ware_code,
        barcode=barcode,
        name=ware_balance_data["name"],
        balance=ware_balance_data["balance"],
        segment=ware_balance_data.get("segment"),
        balance_site=ware_balance_data.get("balanceSite"),
        site_info=ware_site_info,
        measure=barcode_info["data"].get("unit", {"name": ""}).get("name"),
    )

    return ware


def _update_ware_sites(sites_info: list) -> list:
    ware_site_info = set()
    for info in sites_info:
        if not info["site"]:
            continue
        site = SiteInfo.objects.create_or_update(
            barcode=info["barcode"], site=info["site"]
        )
        ware_site_info.add(site)

    return list(ware_site_info)


def get_services() -> list:
    services = []
    if not config.ESHOP_DELIVERY_BARCODE:
        logger.warning("Не настроена константа ESHOP_DELIVERY_BARCODE")
    else:
        services.append(config.ESHOP_DELIVERY_BARCODE)

    if not config.ESHOP_PACKING_BARCODE:
        logger.warning("Не настроена константа ESHOP_PACKING_BARCODE")
    else:
        services.append(config.ESHOP_PACKING_BARCODE)

    return services
