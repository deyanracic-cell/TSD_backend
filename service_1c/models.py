import datetime
from typing import Any, ClassVar, Dict

from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
import mongoengine
from rest_framework.authtoken.models import Token


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_auth_token(sender, instance=None, created=False, **kwargs):
    if created:
        Token.objects.create(user=instance)


class RequestAuth(mongoengine.Document):
    """Инф по пользователю из 1с"""

    user_id: ClassVar[models.TextField] = models.TextField(
        verbose_name="Код пользователя", max_length=255, null=True, blank=True
    )
    name: ClassVar[models.TextField] = models.TextField(
        verbose_name="Доменное имя", max_length=255, null=True, blank=True
    )
    last_success: ClassVar[models.TextField] = models.TextField(
        verbose_name="Последний успешный сеанс", max_length=255, blank=True
    )
    token: ClassVar[models.TextField] = models.TextField(
        verbose_name="Токен", max_length=255, blank=True
    )
    is_authenticated: ClassVar[models.BooleanField] = models.BooleanField(
        verbose_name="Авторизован", default=False, blank=True
    )
    # token = Token.objects.create(isinstance())


class Document1c(mongoengine.DynamicDocument):
    """Абстракный класс для работы с кэшем"""

    last_update_cache = mongoengine.DateTimeField(default=datetime.datetime.now())
    cache_time_life = 60 * 1

    @property
    def is_update_cache(self):
        """Метод для проверки необходимости обновления кеша"""
        if (
            datetime.datetime.now() - self.last_update_cache
        ).seconds > self.cache_time_life:
            return True
        return False

    meta: ClassVar[Dict[str, Any]] = {"abstract": True}
