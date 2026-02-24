import time
import requests
import logging

from json import JSONDecodeError

from e_shop.exceptions import EShopException

logger = logging.getLogger(__name__)


class BitrixShopApi:
    BASE_URL = "https://shop.samberi.com"
    ORDER_LIST_URL = f"{BASE_URL}/local/ajax/samberi_orders_after_timestamp.php"
    ORDER_DETAIL_URL = f"{BASE_URL}/local/ajax/samberi_order_detail.php"

    @staticmethod
    def get_orders() -> dict:
        """Получить заказы интернет-магазина"""
        try:
            response = requests.get(
                BitrixShopApi.ORDER_LIST_URL,
                params={"timestamp": str(int(time.time()))},
            )
            response.raise_for_status()
            return response.json()

        except requests.exceptions.RequestException as e:
            logger.error(
                f"Ошибка выполнения запроса к {BitrixShopApi.ORDER_LIST_URL}. {e}"
            )
            raise EShopException("Ошибка загрузки заказов из интернет-магазина.")

        except JSONDecodeError as e:
            logger.error(
                f"Ошибка чтения данных заказов с {BitrixShopApi.ORDER_LIST_URL}. {e}"
            )
            raise EShopException("Ошибка чтения данных заказов из интернет-магазина.")

    @staticmethod
    def get_order(order_id: int) -> dict:
        try:
            response = requests.get(
                BitrixShopApi.ORDER_DETAIL_URL, params={"id": order_id}
            )
            response.raise_for_status()
            return response.json()

        except requests.exceptions.RequestException as e:
            logger.error(
                f"Ошибка загрузки заказа #{order_id} {BitrixShopApi.ORDER_DETAIL_URL}. {e}"
            )
            raise EShopException(
                f"Ошибка загрузки заказа #{order_id} из интернет-магазина."
            )

        except JSONDecodeError as e:
            logger.error(
                f"Ошибка чтения данных заказов с {BitrixShopApi.ORDER_DETAIL_URL}. {e}"
            )
            raise EShopException(
                f"Ошибка чтения данных заказа #{order_id} из интернет-магазина."
            )

    @staticmethod
    def get_order_url(order_id: int) -> str:
        return f"{BitrixShopApi.ORDER_DETAIL_URL}?id={order_id}"
