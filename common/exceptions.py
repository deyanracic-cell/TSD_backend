class BaseAppException(Exception):
    """Базовое исключение для приложений проекта."""

    pass


class KafkaMessageSendError(BaseAppException):
    """Ошибка отправки сообщения в кафку."""

    pass


class BaseCrititcalError(BaseAppException):
    """Критическая ошибка в работе системы."""

    pass
