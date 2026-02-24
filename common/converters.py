from datetime import datetime


class DateConverter:
    """Конвертор элемента маршрута типа дата в формате: YYYY-mm-dd"""

    regex = r"\d{4}-\d{2}-\d{2}"
    format = r"%Y-%m-%d"

    def to_python(self, value: str) -> datetime:
        return datetime.strptime(value, self.format)

    def to_url(self, value: datetime) -> str:
        return value.strftime(self.format)
