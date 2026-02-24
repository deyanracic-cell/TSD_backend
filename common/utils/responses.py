from rest_framework.response import Response


def custom_response(
    data: dict,
    status: int = 200,
    message: str = "",
    error: bool = False,
    error_code: int = 0,
) -> Response:
    """Формирует стандартный формат ответа АПИ принятый в проекте."""
    if error and error_code == 0:
        error_code = 1

    return Response(
        {
            "error": error,
            "code": error_code,
            "message": message,
            "data": data,
        },
        status=status,
    )


def custom_response_client_error(
    data: dict,
    status: int = 400,
    message: str = "",
    error_code: int = 1,
) -> Response:
    """Формирует стандартный ответ с ошибкой клиент."""
    return custom_response(
        data,
        status=status,
        message=message,
        error=True,
        error_code=error_code,
    )


def custom_response_server_error(
    data: dict,
    status: int = 500,
    message: str = "",
    error_code: int = 1,
) -> Response:
    """Формирует стандартный ответ с ошибкой сервера."""
    return custom_response(
        data,
        status=status,
        message=message,
        error=True,
        error_code=error_code,
    )
