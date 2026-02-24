from datetime import timedelta, datetime
from typing import Tuple


def get_half_hour_period(input_date: datetime) -> Tuple[datetime, datetime]:
    """
    Возвращает кортеж с началом и окончанием получасового периода,
    в который попадает указанная дата.

    :param input_date: Дата и время
    :type input_date: datetime
    :return: Кортеж с началом и окончанием получасового периода
    :rtype: Tuple[datetime, datetime]
    """
    half_hour_start = datetime(
        input_date.year,
        input_date.month,
        input_date.day,
        input_date.hour,
        30 * (input_date.minute // 30),
    )
    half_hour_end = half_hour_start + timedelta(minutes=30)

    half_hour_start = half_hour_start.replace(tzinfo=input_date.tzinfo)
    half_hour_end = half_hour_end.replace(tzinfo=input_date.tzinfo)

    return half_hour_start, half_hour_end
