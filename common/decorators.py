import functools

from django.core.exceptions import ImproperlyConfigured
from django.db.utils import OperationalError
from rest_framework.response import Response
from rest_framework.exceptions import NotFound, APIException
from django.utils import timezone

from common.cashbox.exceptions import CashboxException
from e_shop.exceptions import EShopException
from service_1c.exceptions import API1CServiceException
from soft_cheque_interface.exceptions import SCIException
from set_kit_x.exceptions import SetKitXException
from soft_cheques.exceptions import SoftChequeException
from hms_auth.models import HMSUser


def handle_error(set_datetime=False):
    def decorator(method):
        @functools.wraps(method)
        def wrapper(self, request, *args, **kwargs):
            try:
                r = method(self, request, *args, **kwargs)
                if isinstance(r, Response):
                    return r
                result = {"result": r, "error": False}
                if set_datetime:
                    result["datetime"] = timezone.now()
                return Response(result)
            except AssertionError as e:
                error = e.message
                return Response(
                    {
                        "error": True,
                        "code": error.get("code") if isinstance(error, dict) else None,
                        "message": error.get("message")
                        if isinstance(error, dict)
                        else error,
                    }
                )
            except (
                SCIException,
                SetKitXException,
                SoftChequeException,
                EShopException,
                API1CServiceException,
            ) as e:
                try:
                    details = e.details
                except AttributeError:
                    details = None
                return Response(
                    {
                        "error": True,
                        "code": e.code,
                        "message": e.message,
                        "details": details,
                    }
                )
            except (ImproperlyConfigured, OperationalError) as e:
                return Response(
                    {
                        "error": True,
                        "code": e.code,
                        "message": e.message,
                    }
                )

        return wrapper

    return decorator


def handle_user():
    def decorator(method):
        @functools.wraps(method)
        def wrapper(self, request, *args, **kwargs):
            user_id = request.data.get("user_id")
            request.user = HMSUser.objects(UserId=user_id).first()
            return method(self, request, *args, **kwargs)

        return wrapper

    return decorator


def handle_error_new():
    """
    Базовая обертка для перехвата ошибок api обработчиков и передачи их мобильному приложению в стандартном формате.
    """

    def decorator(method):
        @functools.wraps(method)
        def wrapper(self, request, *args, **kwargs):
            try:
                r = method(self, request, *args, **kwargs)
                if isinstance(r, Response):
                    return r

                return Response(
                    {"error": False, "code": 0, "message": "", "detail": "", "data": r}
                )
            except NotFound as e:
                return Response(
                    {
                        "error": True,
                        "code": getattr(e, "code", 1),
                        "message": getattr(e, "message", str(e)),
                        "detail": getattr(e, "detail", ""),
                        "data": None,
                    },
                    status=404,
                )
            except (
                EShopException,
                SetKitXException,
                SoftChequeException,
                SCIException,
                API1CServiceException,
                CashboxException,
            ) as e:
                return Response(
                    {
                        "error": True,
                        "code": getattr(e, "code", 1),
                        "message": getattr(e, "message", str(e)),
                        "detail": getattr(e, "detail", ""),
                        "data": None,
                    },
                    status=500,
                )
            except APIException as e:
                return Response(
                    {
                        "error": True,
                        "code": getattr(e, "code", 1),
                        "message": getattr(e, "detail", str(e)),
                        "detail": getattr(e, "detail", ""),
                        "data": None,
                    },
                    status=e.status_code,
                )

        return wrapper

    return decorator
