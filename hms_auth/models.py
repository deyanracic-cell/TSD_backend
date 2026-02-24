from typing import ClassVar
from uuid import uuid4

from django.utils import timezone

import mongoengine

from common.user_activity.models import HMSUserActivity, ActivityType
from .services import HMSAuthService
from .exceptions import HMSAuthException, HMSAuthErrors


# Create your models here.


class HMSUserSession(mongoengine.EmbeddedDocument):
    """Сессия пользователя hms"""

    uid = mongoengine.StringField()  # device uid TODO: make log
    start = mongoengine.DateTimeField(null=True, default=None)
    end = mongoengine.DateTimeField(null=True, default=None)
    proxy = mongoengine.StringField()


class HMSUserManager(mongoengine.QuerySet):
    def get_or_create(self, *args, **kwargs):
        return HMSUser.objects(**kwargs).first() or HMSUser.objects.create(**kwargs)

    def get_by_barcode(self, barcode):
        hms_user = HMSAuthService.get_user(barcode)
        if isinstance(hms_user, dict) and hms_user.get("error"):
            raise HMSAuthException(message=hms_user.get("mes"))
        if hms_user and len(hms_user) > 1:
            raise HMSAuthException(HMSAuthErrors.lot_of_hms_users)
        if hms_user and hms_user[0] and hms_user[0].get("isValid"):
            user = HMSUser.objects.get_or_create(barcode=barcode)
            user.modify(
                UserId=hms_user[0].get("UserId"),
                UserFIO=hms_user[0].get("UserFIO"),
                UserName=hms_user[0].get("UserName"),
                UserOS=hms_user[0].get("UserOS"),
                isValid=hms_user[0].get("isValid"),
                isMerch=hms_user[0].get("isMerch"),
                newSession=hms_user[0].get("newSession")
                if hms_user[0].get("newSession") is not None
                else True,
            )
            return user
        raise HMSAuthException(HMSAuthErrors.absent("Пользователь с таким ШК"))


class HMSUser(mongoengine.Document):
    """Пользователь HMS"""

    objects: ClassVar[HMSUserManager]

    meta = {
        "strict": False,
        "collection": "hms_auth_user",
        "queryset_class": HMSUserManager,
    }

    SESSION_TIME = 86400

    UserId = mongoengine.IntField()
    UserFIO = mongoengine.StringField()
    UserName = mongoengine.StringField()
    UserOS = mongoengine.StringField()
    isValid = mongoengine.BooleanField(default=False)
    isMerch = mongoengine.BooleanField(default=False)
    newSession = mongoengine.BooleanField(default=True)
    barcode = mongoengine.StringField()
    uid = mongoengine.StringField()  # device uid TODO: make log
    session_start = mongoengine.DateTimeField(null=True, default=None)
    proxy = mongoengine.StringField()
    sessions = mongoengine.EmbeddedDocumentListField(HMSUserSession)
    id_current_session = mongoengine.StringField()

    def start_session(self, proxy=None, uid=None):
        # if self.session_start and (timezone.now() - self.session_start).seconds > self.SESSION_TIME and not self.isMerch:
        #     self.end_session(end=None)
        if self.session_start is None and self.newSession:
            # if self.isMerch:
            #     params = {'userid': self.UserId}
            #     if proxy:
            #         params.update(proxy=proxy)
            #     merch_start = HMSAuthService.merchandiser_control(params)
            #     if merch_start.get('error'):
            #         raise HMSAuthException(message=merch_start.get('mes'), code=0)
            self.modify(
                session_start=timezone.now(),
                uid=uid,
                proxy=proxy,
                newSession=False,
                id_current_session=str(uuid4()),
            )
            HMSUserActivity.start_activity(
                self.UserId,
                ActivityType.SESSION,
                self.id_current_session,
            )

    def end_session(self, code=None, end=timezone.now()):
        if self.session_start is not None:
            if self.isMerch and not self.newSession:
                merch_end = HMSAuthService.merchandiser_control(
                    {
                        "code": code,
                        "userid": self.UserId,
                    }
                )
                if merch_end.get("error"):
                    raise HMSAuthException(message=merch_end.get("mes"), code=0)
            session = HMSUserSession(
                start=self.session_start, end=end, uid=self.uid, proxy=self.proxy
            )
            HMSUserActivity.end_activity(
                self.UserId,
                ActivityType.SESSION,
                self.id_current_session,
            )
            self.modify(
                push__sessions=session,
                session_start=None,
                uid=None,
                newSession=True,
                proxy=None,
                id_current_session=None,
            )
