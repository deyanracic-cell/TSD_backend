import logging
import time

from ast import Dict
from typing import Any, Callable, List

from nevada.settings import PROFILER_ENABLED

logger = logging.getLogger(__name__)


def time_profiler(f: Callable) -> Callable:
    def wrapper(*args: List, **kwargs: Dict) -> Any:
        if not PROFILER_ENABLED:
            return f(*args, **kwargs)

        t = time.time()
        res = f(*args, **kwargs)

        exec_time = time.time() - t

        if exec_time >= 4:
            mes = "Запрос внешнего API %s превышает 4 секунды: %f сек." % (
                kwargs.get("url") or args[0],
                exec_time,
            )
            logger.warning(mes)
        else:
            logger.debug(
                "Запрос внешнего API %s: %f сек."
                % (kwargs.get("url") or args[0], exec_time)
            )

        return res

    return wrapper
