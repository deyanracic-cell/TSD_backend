class MessagesError(object):
    ERROR_GET_ALL_EMPLOYEES = 1
    ERROR_GET_EMPLOYEES_FOR_DIRECTION = 2
    ERROR_GET_MOVEMENTS = 3
    ERROR_GET_ZONES = 4
    ERROR_PERIOD = 5

    enum_message = dict(
        enumerate(
            [
                "Ошибка получения всех сотрудников из 1с",
                "Ошибка получения сотрудников по направлению из 1с",
                "Ошибка получения событий сотрудников из бд",
                "Ошибка получения зон из 1с",
                "Выбранная дата не доступна",
            ],
            1,
        )
    )

    @staticmethod
    def get_message(code):
        try:
            return MessagesError.enum_message[code]
        except KeyError:
            return "Неизвестная ошибка %s" % code


class ErrorSKUD(Exception):
    """Ошибка обработки задачи"""

    def __init__(self, message=None, code=None):
        self.message = message or MessagesError.get_message(code)
        self.code = code

    def __str__(self):
        return self.message

    def __unicode__(self):
        return self.message
