# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import functools

from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import HMSUser
from .serializers import HMSUserSerializer
from .exceptions import HMSAuthErrors, HMSAuthException

# Create your views here.


def handle_error(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        try:
            return Response({"result": method(self, request), "error": False})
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
        except HMSAuthException as e:
            return Response(
                {
                    "error": True,
                    "code": e.code,
                    "message": e.message,
                    "details": e.details,
                }
            )

    return wrapper


class HMSAuthUserView(viewsets.ViewSet):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @handle_error
    @action(detail=True)
    def get_user(self, request):
        barcode = request.data.get("barcode")
        uid = request.data.get("uid")
        user = HMSUser.objects.get_by_barcode(barcode.upper())
        if not user.isMerch or True:
            user.start_session(uid=uid)
        return HMSUserSerializer(user).data

    @handle_error
    @action(detail=True)
    def start_session(self, request):
        user_id = request.data.get("user_id")
        proxy = request.data.get("proxy")
        uid = request.data.get("uid")
        user = HMSUser.objects(UserId=user_id).first()
        if not user:
            raise HMSAuthException(HMSAuthErrors.absent("Пользователь"))
        user.start_session(uid=uid, proxy=proxy)
        return HMSUserSerializer(user).data

    @handle_error
    @action(detail=True)
    def end_session(self, request):
        user_id = request.data.get("user_id")
        user = HMSUser.objects(UserId=user_id).first()
        if not user:
            raise HMSAuthException(HMSAuthErrors.absent("Пользователь"))
        if user.isMerch:
            code = request.data.get("code")
            user.end_session(code)
        else:
            user.end_session()
        return HMSUserSerializer(user).data
