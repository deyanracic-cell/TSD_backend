class SetmarkException(Exception):
    """Общее исключение для ошибок взаимодействия с Setmark."""

    def __init__(self, message, errors=[]) -> None:
        super().__init__(message)
        self.errors = errors


class SetmarkValidationError(SetmarkException):
    pass
