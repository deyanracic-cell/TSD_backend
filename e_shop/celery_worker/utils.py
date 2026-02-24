import functools
import logging
from typing import Optional

from constance import config
from django.core.cache import cache
from django.conf import settings

logger = logging.getLogger(__name__)


def single_instance_task(lock_key: Optional[str] = None, timeout: Optional[int] = None):
    """
    Декоратор для Celery-задач, чтобы не было более одного одновременного запуска.
    lock_key — ключ в кэше (если не задан, генерится из имени функции).
    timeout — время жизни лока в секундах.
    """
    if timeout is None:
        timeout = config.TASK_MAX_TIME
    shop_code: str = getattr(settings, "SHOP_CODE", "")
    shop_prefix: str = f"{shop_code.lower()}"

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            base_key = lock_key or f"{func.__module__}.{func.__name__}"
            key = f"hms.{shop_prefix}.celery_lock.{base_key}"
            got_lock = cache.add(key, True, timeout)
            if not got_lock:
                logger.info(f"{key}: уже выполняется, пропускаем запуск")
                return
            try:
                return func(*args, **kwargs)
            finally:
                cache.delete(key)

        return wrapper

    return decorator
