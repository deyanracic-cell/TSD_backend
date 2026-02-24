class API1CServiceException(Exception):
    """Ошибка сервиса 1с"""

    message = ""

    def __init__(self, response, request=None):
        self.message = response.text
        self.code = response.status_code
