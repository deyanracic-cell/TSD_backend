from typing import Any, Dict

from e_shop.exceptions import EShopException

IGNORED_EXCEPTIONS = (EShopException,)


def before_send(event: Any, hint: Dict) -> Any:
    """Хук, который срабатывает перед отправкой сообщеиня в Sentry."""

    if "exc_info" in hint:
        exc_type, exc_value, _ = hint["exc_info"]
        if isinstance(exc_value, IGNORED_EXCEPTIONS):
            return None  # Возвращаем None для игнорирования события в Sentry

    return event
