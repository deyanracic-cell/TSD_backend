import logging
from typing import List

from constance import config

from common.setmark.exceptions import SetmarkException
from common.setmark.setmark import SetmarkService, ProductType, MarkData, ProductTypeHMS
from e_shop.exceptions import EShopException
from e_shop.models import WarePickingMark

logger = logging.getLogger(__name__)


def reserve_mark_by_order_in_setmark(
    order_num: str, mark: str, mark_type: ProductTypeHMS
) -> None:
    """Резервирует для продажи марку честного знака в сервисе СетМарк.

    Args:
        order_num (str): номер заказа по которому выполняется резерв.
        mark (str): резервируемая марка.
        mark_type (str): тип резервируемой марки (в формате HMS 1C).

    Raises:
        EShopException: ошибка резервирования.
    """
    if not config.SETMARK_ENABLE:
        logger.debug(
            "СетМарк: резерв марки не выполнен, т.к. сервис СетМарк отключен в настройках. Заказ: #{order_num}, марка: {mark}"
        )
        return

    mark_data = MarkData(mark, ProductType.from_product_type_hms(mark_type))
    if mark_data.product_type == ProductType.DEFAULT:
        logger.info(
            f"СетМарк: марка ({mark}) обработана без проверки в СетМарк, её тип ({mark_type}) не поддерживается."
        )
        return

    setmark = SetmarkService(
        config.SETMARK_URL,
        config.SETMARK_SHOP_ID,
        config.SETMARK_SHOP_INN,
        config.SETMARK_CASHBOX_ID,
    )

    try:
        setmark.mark_is_available_for_sale(mark_data)
        setmark.add_reserve_mark(order_num, mark_data)

    except SetmarkException as e:
        logger.error(f"СетМарк: ошибка резерва в СетМарк: {e}")
        raise EShopException(f"Ошибка резерва в СетМарк: {e}")


def set_reserve_mark_by_order_in_setmark(
    order_num: str, ware_marks: List[WarePickingMark]
) -> None:
    """Перезаписывает для продажи все марки по заказу в сервисе СетМарк.

    Args:
        order_num (str): номер заказа по которому выполняется резерв
        ware_marks ([dict]): список марок для перезаписи

    Raises:
        EShopException: ошибка резервирования.
    """

    if not config.SETMARK_ENABLE:
        logger.debug(
            f"СетМарк: резерв марок не выполнен, т.к. сервис СетМарк отключен в настройках. Заказ: #{order_num}"
        )
        return

    marks = [
        MarkData(item.mark, ProductType.from_product_type_hms(item.mark_type))
        for item in ware_marks
    ]

    setmark = SetmarkService(
        config.SETMARK_URL,
        config.SETMARK_SHOP_ID,
        config.SETMARK_SHOP_INN,
        config.SETMARK_CASHBOX_ID,
    )

    try:
        setmark.set_reserve_mark(order_num, marks)
    except SetmarkException as e:
        logger.error(f"СетМарк: ошибка перезаписи резерва в СетМарк: {e}")
        raise EShopException(f"Ошибка перезаписи резерва в СетМарк: {e}")
