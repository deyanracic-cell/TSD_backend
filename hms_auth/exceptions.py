class HMSAuthErrors(object):
    unknown_error = {"code": 0, "message": "Неизвестная ошибка"}

    @staticmethod
    def absent(subject=None):
        return {"code": 1, "message": "%s отсутствует" % subject}

    auth_code_error = {"code": 2, "message": "Не верный код для выхода"}

    lot_of_hms_users = {"code": 3, "message": "Более одного пользователя с данным ШК"}


class HMSAuthException(Exception):
    message = ""
    details = None

    def __init__(self, error=None, message=None, code=None, details=None):
        if not message and not error:
            error = HMSAuthErrors.unknown_error
        if error:
            self.message = error.get("message")
            self.code = error.get("code")
            self.details = error.get("details")
        else:
            self.message = message
            self.code = code
            self.details = details
