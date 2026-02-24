from datetime import datetime


def datetime_to_unixtime(dt: datetime) -> int:
    """Ковертирует дату типа datetime в отметку времени unix.

    Args:
        dt (datetime): дата которую необходимо сконвертировать в  unix формат.

    Returns:
        int: числовая отметка времени эпохи unix.
    """
    return int(dt.timestamp())
