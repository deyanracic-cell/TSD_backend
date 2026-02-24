class CashboxException(Exception):
    """
    Общее исключение для ошибок при работе с кассовым сервисом.
    """

    def __init__(self, message) -> None:
        self.message = message
        super().__init__(self.message)

    def __str__(self) -> str:
        return self.message


class CashboxDocumentNotFoundException(CashboxException):
    """
    Ошибка поиска документа в кассовом сервисе.
    """

    def __init__(self, message) -> None:
        super().__init__(message)
