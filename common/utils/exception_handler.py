import logging

from typing import Any

from django.forms import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc: Exception, context: Any) -> Response:
    """Обработка исключений."""

    handlers = {
        "ValidationError": _handle_validation_error,
        "EShopException": _handle_generic_error,
        "SetKitXException": _handle_generic_error,
        "SoftChequeException": _handle_generic_error,
        "SCIException": _handle_generic_error,
        "API1CServiceException": _handle_generic_error,
        "CashboxException": _handle_generic_error,
    }

    logger.exception(exc)

    response = exception_handler(exc, context)
    if response is None:
        response = Response(data={}, status=500)

    exception_class = exc.__class__.__name__
    if exception_class in handlers:
        return handlers[exception_class](exc, context, response)

    return Response(
        {
            "error": True,
            "code": getattr(exc, "code", 1),
            "message": getattr(exc, "message", str(exc)),
            "detail": getattr(exc, "detail", ""),
            "data": None,
        },
        status=500,
    )


def _handle_validation_error(
    exc: ValidationError, context: Any, response: Response
) -> Response:
    """Формирование ответа для ошибок валидации."""
    if not exc.args:
        return _handle_generic_error(exc, context, response)

    message = ""
    for errors_by_field in exc.args:
        message += _validation_errors_to_str(errors_by_field)

    return Response(
        {
            "error": True,
            "code": getattr(exc, "code", 1),
            "message": message,
            "detail": getattr(exc, "detail", ""),
            "data": None,
        },
        status=400,
    )


def _validation_errors_to_str(errors: Any) -> str:
    if isinstance(errors, str):
        return errors

    message = ""
    if isinstance(errors, list):
        for error in errors:
            message += _validation_errors_to_str(error)
    if isinstance(errors, dict):
        for field, errors in errors.items():
            message += "{}.{}".format(field, _validation_errors_to_str(errors))
        return message
    return message


def _handle_generic_error(exc: Any, context: Any, response: Response) -> Response:
    """Общий обработчик исключений по умолчанию."""
    return Response(
        {
            "error": True,
            "code": getattr(exc, "code", 1),
            "message": getattr(exc, "message", str(exc)),
            "detail": getattr(exc, "detail", ""),
            "data": None,
        },
        status=500,
    )
