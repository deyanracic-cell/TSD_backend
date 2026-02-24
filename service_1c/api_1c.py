import logging
from requests.auth import HTTPBasicAuth

import requests
from rest_framework.exceptions import (
    PermissionDenied,
    MethodNotAllowed,
    AuthenticationFailed,
    APIException,
)

from common.profilers import time_profiler
from nevada.settings import (
    C1_ROOT_URL,
    C1_HTTP_HEADERS,
    ADMINS,
    LOGIN_PASSWORD_1C,
)
from common.helpers import send_mail
from service_1c.exceptions import API1CServiceException

logger = logging.getLogger(__name__)


class API1CService(object):
    """Работа с апи 1с"""

    ROOT_URL = C1_ROOT_URL
    HEADERS = C1_HTTP_HEADERS

    LOGIN_1C, PASSWORD_1C = LOGIN_PASSWORD_1C.split(":")
    AUTH_1C = HTTPBasicAuth(LOGIN_1C, PASSWORD_1C)

    BARCODE_INFO = "barcodeinfo/"

    @staticmethod
    def __write_log(request, log_type="info"):
        str_log = "status %s => %s" % (request.status_code, request.url)
        log = getattr(logger, log_type)
        log(str_log)

    @staticmethod
    @time_profiler
    def get_auth_1c(url=None, params=None, **kwargs):
        url = API1CService.normalize_url(url)
        r = requests.get(
            url,
            auth=API1CService.AUTH_1C,
            params=params,
            headers=API1CService.HEADERS,
            timeout=60,
        )
        if r.status_code == 200:
            # self.__write_log(r)
            return r.json()
        elif r.status_code == 404:
            return False
        elif r.status_code == 500:
            raise API1CServiceException(r)
        else:
            API1CService.handler_error(r, kwargs.get("ext_emails"))

    @staticmethod
    @time_profiler
    def post_auth_1c(url=None, data=dict, **kwargs):
        url = API1CService.normalize_url(url)
        r = requests.post(
            url,
            auth=API1CService.AUTH_1C,
            params=kwargs.get("params"),
            headers=kwargs.get("headers", API1CService.HEADERS),
            json=data,
            timeout=60,
        )

        if r.status_code == 200:
            # self.__write_log(r)
            return r.json()
        elif r.status_code == 404:
            return None
        elif r.status_code == 500:
            raise API1CServiceException(r)
        else:
            API1CService.handler_error(r, kwargs.get("ext_emails"))

    @staticmethod
    @time_profiler
    def put_auth_1c(url=None, data=dict, params=None):
        url = API1CService.normalize_url(url)
        r = requests.put(
            url,
            auth=API1CService.AUTH_1C,
            params=params,
            headers=API1CService.HEADERS,
            json=data,
            timeout=60,
        )

        if r.status_code == 200:
            # self.__write_log(r)
            return r.json()
        elif r.status_code == 404:
            return None
        elif r.status_code == 500:
            raise API1CServiceException(r)
        else:
            API1CService.handler_error(r)

    @staticmethod
    def barcode_info(barcode):
        """Информация о штрих-коде"""
        _info = API1CService.get_auth_1c(API1CService.BARCODE_INFO + barcode)
        if _info and not _info.get("error"):
            return _info
        return dict()

    @staticmethod
    def handler_error(r, ext_emails=None):
        # self.__write_log_string(r, "error")
        if r.status_code == 401:
            raise AuthenticationFailed()
        elif r.status_code == 403:
            raise PermissionDenied()
        elif r.status_code == 405:
            raise MethodNotAllowed(r.request.method)
        else:
            message = """
            <p>url: %s</p>
            <p>method: %s</p>
            <p>content: %s</p>
            <p>code %s</p>
            <p>headers: %s</p>
            <p>body: %s</p>
            """ % (
                r.url,
                r.request.method,
                r.content,
                r.status_code,
                r.headers,
                r.request.body,
            )
            emails = [it[1] for it in ADMINS]
            if ext_emails:
                emails.extend(ext_emails)
            send_mail("1c API Exception", message, emails)
            raise APIException(r.content, r.status_code)

    @staticmethod
    def normalize_url(url):
        """
        Нормализует относительный url обращения к методам 1C и дополняет его до полного пути с учетом домена.

        Args:
            url (string): путь до метода API, который будет нормальзован.

        Returns:
            string: нормальзованный путь к методу API.
        """
        return (
            "/".join((API1CService.ROOT_URL, url))
            if url
            else API1CService.ROOT_URL + "/"
        )
