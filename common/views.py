import os
import fnmatch
import errno
from math import ceil
from typing import ClassVar, Optional, Tuple

import re
from django.http import Http404, HttpResponse
from django.shortcuts import render
from rest_framework import viewsets
from rest_framework.authentication import BasicAuthentication, TokenAuthentication
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import HMSError

# from .authentication import TokenUserAuthentication

from nevada.settings import (
    MEDIA_ROOT,
    LOCAL_DOMAIN,
    BASE_DIR,
    NGINX_ACCESS_LOG,
    NGINX_ERROR_LOG,
    MAIN_LOG,
)
from handler_sql.test import test_connection


class AuthApiViewSet(viewsets.ViewSet):
    authentication_classes = (
        BasicAuthentication,
        TokenAuthentication,
    )
    permission_classes = (AllowAny,)


class ErrorLogViewSet(viewsets.ViewSet):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @action(detail=True)
    def log_error(self, request):
        user_id = request.data.get("user_id")
        message = request.data.get("message")
        name = request.data.get("name")
        url = request.data.get("url")
        device_info = request.data.get("device_info")
        try:
            HMSError.objects.create(
                user_id=str(user_id),
                message=message,
                name=name,
                url=url,
                device_info=device_info,
            )
            return Response({"error": False})
        except Exception:
            return Response({"error": True})

    @action(detail=True)
    def log_expire(self, request):
        HMSError.clear_expire()
        return Response({"error": False})


class DebuggerViewSet(AuthApiViewSet):
    def test_databases(self, request):
        result = test_connection()
        return Response(result)

    def download_log(self, log_name):
        with open(log_name) as f:
            response = HttpResponse(f.read(), content_type="text/plain")
            response["Content-Disposition"] = "attachment; filename={0}".format(
                log_name
            )
            return response

    def hms_logs(self, request, logs_name=MAIN_LOG):
        if request.GET.get("download") == "1":
            response = self.download_log(logs_name)
        else:
            page = int(request.GET.get("page") or "1")
            logs, count_pages = self.get_logs(logs_name, page - 1 if page > 0 else 0)

            max_pages = 20
            max_pages = (max_pages, count_pages)[count_pages < max_pages]
            start_page = 1
            end_page = max_pages

            if page > max_pages / 2:
                end_page = page + max_pages / 2
                start_page = end_page - max_pages
                if count_pages < end_page:
                    end_page = count_pages

            if count_pages < page:
                raise Http404
            response = render(
                request,
                "logs.html",
                dict(
                    iter_count_pages=list(range(start_page, end_page + 1)),
                    count_pages=count_pages,
                    next_page=page + 1,
                    prev_page=page - 1,
                    logs=logs,
                ),
            )

        return response

    def nginx_access_log(self, request):
        response = self.hms_logs(request, logs_name=NGINX_ACCESS_LOG)
        return response

    def nginx_error_log(self, request):
        response = self.hms_logs(request, logs_name=NGINX_ERROR_LOG)
        return response

    def get_logs(self, log_name, page, count_last_lines=300):
        try:
            with open(os.path.join(BASE_DIR, log_name)) as _f:
                logs = _f.readlines()
                _len = logs.__len__()
                count_pages = int(ceil(float(_len) / count_last_lines))
                logs.reverse()
                offset = page * count_last_lines
                logs = logs[offset : count_last_lines + offset]

                def iter_logs():
                    j = 0
                    for i in range(
                        -(_len - offset), -(_len - offset - count_last_lines)
                    ):
                        try:
                            color = re.search(r"(WARNING)|(ERROR)|(DEBUG)", logs[j])
                            if color:
                                color = color.group().lower()
                            yield [color, abs(i), logs[j]]
                            j += 1
                        except IndexError:
                            break

                return iter_logs(), count_pages
        except IOError:
            raise Http404


class BaseUploadFile(AuthApiViewSet):
    file_path: ClassVar[str] = MEDIA_ROOT
    content_type: ClassVar[Optional[Tuple[str, ...]]] = None
    max_size: ClassVar[int] = 1024 * 1024  # (1024*1024) == 1 мегабайт

    def mk_directory(self, dir=None):
        file_path = dir if dir else self.file_path

        try:
            if not os.path.exists(os.path.dirname(file_path)):
                os.makedirs(file_path)
            return True
        except OSError as exc:  # Guard against race condition
            if exc.errno != errno.EEXIST:
                raise OSError(exc.errno)
            return False

    def write_file(self, _file, file_name=None):
        try:
            with open(
                "{0}/{1}".format(self.file_path, file_name or _file.name), "wb"
            ) as f:
                f.write(bytearray(_file.read()))
                return True
        except IOError:
            return False

    def save_file(self, _file, file_name=None):
        response = dict(error=True)

        if self.mk_directory():
            if (
                _file
                and self.content_type is not None
                and _file.content_type in self.content_type
                and self.max_size > _file.size
            ):
                if self.write_file(_file, file_name):
                    response = dict(error=False)
                else:
                    response.update(message="Не удалось записать файл")
            elif not _file:
                response.update(message="Файл не был загружен")
        else:
            response.update(message="Ошибка создания директории")

        return response

    def find(self, pattern, path):
        result = []
        for root, dirs, files in os.walk(path):
            for name in files:
                if fnmatch.fnmatch(name, pattern):
                    result.append(os.path.join(root, name))
        return result


class UploadPhoto(BaseUploadFile):
    """Загрузка изображений на сервер"""

    file_path = os.path.join(MEDIA_ROOT, "images")
    content_type = "image/jpeg", "image/png", "image/gif"
    max_size = 1024 * 1024 * 3
    url = "%s/media/images/" % LOCAL_DOMAIN

    @action(detail=True)
    def unload_photo(self, request):
        photo = request.FILES.get("photo")
        response = self.save_file(photo)
        if response.get("error") is False:
            response.update(url_photo=self.url + photo.name)
        return Response(response)
