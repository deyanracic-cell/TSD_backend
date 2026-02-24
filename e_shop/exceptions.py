class ErrorMessages(object):
    ERROR_TASK_NOT_FOUND = 1
    ERROR_ADD_ORDER = 2
    ERROR_ORDER_EXISTS = 3
    ERROR_NOT_FOUND_ORDER = 4
    ERROR_GET_PRODUCT_INFO = 5
    ERROR_GET_ORDER = 6
    ERROR_PENDING_ORDER = 7
    ERROR_ORDER_IS_COMPLETE = 8
    ERROR_ORDER_ADDED = 9
    ERROR_ORDER_ADDED_AND_PAUSE = 10
    ERROR_ORDER_NOT_COMPLETE = 11
    SOFT_CHEQUES_ERROR = 12
    ERROR_ZONE_NOT_FOUND = 13
    ERROR_ZONE_UPDATE = 14
    ERROR_PICKING_ADD_ZONE = 15
    ERROR_NO_ZONE = 16

    enum_message = dict(
        enumerate(
            [
                "Нет активных задач",
                "Ошибка добавления заказа",
                "Заказ уже добавлен!",
                "Заказ не найден",
                "Не удалось получить информацию о товарах",
                "Ошибка получения заказа из CRM",
                "Заказ уже отбирается другим пользователем",
                "Заказ уже завершен",
                "Заказ уже добавлен",
                "Заказ добавлен и стоит на паузе",
                "Заказ не отобран",
                "База мягких чеков недоступна",
                "Зона отсутсвует",
                "Не удалось обновить зону",
                "Не удалось добавить зону",
                "Нет зон для отборки",
            ],
            1,
        )
    )

    @staticmethod
    def get_message(code):
        try:
            return ErrorMessages.enum_message[code]
        except KeyError:
            return "Неизвестная ошибка %s" % code


class EShopException(Exception):
    """Ошибка Отборки интернет магазина"""

    message = ""

    def __init__(self, message=None, code=None):
        self.message = message or ErrorMessages.get_message(code)
        self.code = code

    def __str__(self):
        return self.message

    def __unicode__(self):
        return self.message


class EShopOrderLoadWareException(EShopException):
    pass
