import functools
import requests
import json

from .exceptions import SetmarkException


def request_error_handler(wrapped):
    """Декоратор для обработки сетевых ошибок при запросах в СетМарк.

    Args:
        wrapped (function): обрачиваемый метод класса.

    Returns:
        functions: декорированный метод.
    """

    @functools.wraps(wrapped)
    def _wrapper(self, *args, **kwargs):
        try:
            return wrapped(self, *args, **kwargs)

        except requests.exceptions.Timeout as e:
            raise SetmarkException(
                f"Превышен таймаут на подключение к сервису СетМарк: {e}"
            )

        except requests.exceptions.HTTPError as e:
            raise SetmarkException(
                f"HTTP подключение к сервису СетМарк вернуло ошибку: {e}"
            )

        except requests.exceptions.ConnectionError as e:
            raise SetmarkException(
                f"Ошибка установки соединения с сервисом СетМарк: {e}"
            )

        except requests.exceptions.RequestException as e:
            raise SetmarkException(f"Ошибка запроса в СетМарк: {e}")

        except json.JSONDecodeError as e:
            raise SetmarkException(f"Неизвестный формат ответа сервиса СетМарк: {e}")

    return _wrapper
