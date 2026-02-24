class ErrorMessagesDB(object):
    ERROR_CONNECT_DATA_BASE = 1
    ERROR_TYPE_REPLACE_DATA = 2
    ERROR_TYPE_REPLACE_DATA_ITEM = 3
    ERROR_MISSING_SQL_QUERY = 4

    enum_message = dict(
        enumerate(
            [
                "Ошибка подключения к базе",
                "Неверный тип заменяемых данных Allowed (dict or list|tuple ((key, value),)",
                "Неверный тип данных. Allowed (str, unicode, datetime, date, int, float, Decimal)",
                "Отсутвует SQL запрос",
            ],
            1,
        )
    )

    @staticmethod
    def get_message(code):
        try:
            return ErrorMessagesDB.enum_message[code]
        except KeyError:
            return "Неизвестная ошибка %s" % code


class HandlerSQLException(Exception):
    """Ошибка работы с базами данных"""

    message = ""

    def __init__(self, message=None, code=None):
        self.message = message or ErrorMessagesDB.get_message(code)

    def __str__(self):
        return self.message

    def __unicode__(self):
        return self.message
