from datetime import datetime


def start_of_day(date: datetime) -> datetime:
    """Определяет начало дня для date."""
    return date.replace(hour=0, minute=0, second=0, microsecond=0)


def end_of_day(date: datetime) -> datetime:
    """Определяет конец дня для date."""
    return date.replace(hour=23, minute=59, second=59, microsecond=999999)


def date_in_range(date: datetime, range: tuple) -> bool:
    """Проверяет вхождение даты в диапазон дат range."""
    return range[0] <= date <= range[1]


def delete_gs1_symbol(string: str) -> str:
    """Удаляет из переданной строки GS1 символ, использующийся как разделитель в марках честного знака."""
    return string.replace("\u001d", "")
