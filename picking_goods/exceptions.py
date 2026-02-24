class MessagesError(object):
    ERROR_GET_TASK = 1
    ERROR_GET_PALLETS = 2
    ERROR_NOT_ACTIVE_TASK = 3
    ERROR_NOT_WARES_FROM_PICKING = 4
    ERROR_CREATE_VIRTUAL_PALLET = 5
    ERROR_CREATE_TASK = 6
    ERROR_CREATE_TASK_1C = 7
    ERROR_WARE_NOT_FOUND = 8
    ERROR_REMOVE_WARE = 9
    ERROR_AMOUNT_LESS_OR_ZERO = 10
    ERROR_RELOCATE_WARE = 11
    ERROR_REMOVE_PALLET = 12
    ERROR_GET_TRASH_PALLET = 13

    enum_message = dict(
        enumerate(
            [
                "Ошибка получения задачи",
                "Ошибка получения паллет",
                "Нет активных задач",
                "Нет товаров для отборки",
                "Ошибка создания виртуальной паллеты",
                "Ошибка создания задачи",
                "Ошибка создания задачи в 1c",
                "Товар не найден",
                "Ошибка удаления товара",
                "Количество не может быть меньше или равно 0",
                "Ошибка перемещения товара",
                "Ошибка удаления паллеты",
                "Ошибка создания мусорной паллеты",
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


class ErrorPickingTask(Exception):
    """Ошибка обработки задачи"""

    def __init__(self, message=None, code=None):
        self.message = message or MessagesError.get_message(code)
        self.code = code

    def __str__(self):
        return self.message

    def __unicode__(self):
        return self.message
