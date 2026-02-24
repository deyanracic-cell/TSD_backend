class SoftChequeErrors(object):
    unknown_error = {"code": 0, "message": "Неизвестная ошибка"}
    soft_cheques_error = {"code": 1, "message": "База мягких чеков недоступна"}

    @staticmethod
    def no_data(subject=""):
        return {"code": 2, "message": "Отсутсвует %s" % subject}

    no_ware = {"code": 3, "message": "Не удалось найти товар"}

    @staticmethod
    def absent(subject):
        return {"code": 3, "message": "Не удалость найти %s" % subject}

    no_delivery_unit = {"code": 4, "message": "Отсутсвует ед доставки"}

    @staticmethod
    def already_exists(subject=""):
        return {"code": 5, "message": "%s уже есть" % subject}

    @staticmethod
    def delete_error(subject=""):
        return {"code": 6, "message": "Нельзя удалить %s" % subject}

    wrong_format = {"code": 7, "message": "Не верный формат данных"}

    soft_cheques_create = {"code": 8, "message": "Не удалось создать мягкий чек"}

    @staticmethod
    def soft_cheques_price_error(subject=""):
        return {"code": 9, "message": "Не удалось получить цену товара %s" % subject}


class SoftChequeException(Exception):
    message = ""
    details = None

    def __init__(self, error=None, message=None, code=None, details=None):
        if not message and not error:
            error = SoftChequeErrors.unknown_error
        if error:
            self.message = error.get("message")
            self.code = error.get("code")
            self.details = error.get("details")
        else:
            self.message = message
            self.code = code
            self.details = details
