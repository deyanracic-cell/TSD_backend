import os

from celery import shared_task
from .api_1c import API1CSKUD

from django.core import management

from nevada.settings import ADMINS, SKUD_SUPPORT
from skud.exceptions import ErrorSKUD
from common.helpers import send_mail


@shared_task(name="send_hours_task")
def send_hours_task(day=None):
    management.call_command("send_hours", date=day)


@shared_task(name="send_hours_employee")
def send_hours_employee(day, data):
    try:
        API1CSKUD.send_hours(day, data, ext_emails=SKUD_SUPPORT)
    except ErrorSKUD as e:
        emails = [x[1] for x in ADMINS]
        emails.extend(SKUD_SUPPORT)
        send_mail(
            send_to=emails,
            subject="SKUD: Error Send HOUR to 1c (%s)" % os.environ.get("HMS_CONF"),
            message=str(e),
        )
