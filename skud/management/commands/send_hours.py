import datetime

import os

from django.core import management
from django.core.management.base import BaseCommand
from requests.exceptions import ConnectTimeout

from common.helpers import send_mail
from handler_sql.exceptions import HandlerSQLException
from skud.exceptions import ErrorSKUD, MessagesError
from skud.models import Employees, SKUDDaemonInfo
from skud.serializers import EmployeesHoursSerializer
from skud.api_1c import API1CSKUD
from pymssql import DatabaseError
from nevada.settings import ADMINS, SKUD_SUPPORT


class Command(BaseCommand):
    help = """
            Отправляет часы сотрудников в 1с
           """

    def add_arguments(self, parser):
        parser.add_argument("--date", type=str, nargs="?")
        parser.add_argument("--error", type=bool, nargs="?", default=True)

    def handle(self, *args, **options):
        daemon_info = SKUDDaemonInfo()

        if options.get("error"):
            for error_date in daemon_info.send_error:
                management.call_command("send_hours", date=error_date, error=False)
            daemon_info = SKUDDaemonInfo()

        select_date = datetime.datetime.now() - datetime.timedelta(days=1)
        _date = options.get("date")

        if _date:
            try:
                select_date = datetime.datetime.strptime(_date, "%Y-%m-%d")
            except ValueError:
                self.stdout.write("No valid date! format: YYYY-MM-DD")
                exit()

        elif select_date.hour < 11:
            # Выгрузка часов не раньше 11 утра
            exit()

        str_date = select_date.strftime("%Y-%m-%d")

        if not _date and str_date in daemon_info.complete_dates:
            exit()

        try:
            employees = Employees.objects.get_all_employees(select_date)
            data = EmployeesHoursSerializer(employees).data
            len_data = len(data["data"])

            print("Найдено сотрудников: %d" % len_data)
            print("За период %s - %s" % employees.current_period)

            if len_data:
                response = API1CSKUD.send_hours(
                    select_date, data=data, ext_emails=SKUD_SUPPORT
                )
                print(response["mes"])

            daemon_info.send_error = list(
                filter(lambda x: x != str_date, daemon_info.send_error)
            )
            daemon_info.complete_dates.append(str_date)
            daemon_info.complete_dates = daemon_info.complete_dates[-10:]
            daemon_info.complete_dates = [_d for _d in set(daemon_info.complete_dates)]
            daemon_info.save()

        except (
            ErrorSKUD,
            DatabaseError,
            AssertionError,
            HandlerSQLException,
            ValueError,
            ConnectTimeout,
        ) as e:
            if not (isinstance(e, ErrorSKUD) and e.code == MessagesError.ERROR_PERIOD):
                daemon_info.send_error.append(str_date)
                daemon_info.send_error = [d for d in set(daemon_info.send_error)]
                daemon_info.save()
            emails = list(map(lambda x: x[1], ADMINS))
            emails.extend(SKUD_SUPPORT)
            send_mail(
                send_to=emails,
                subject="SKUD: Error Send HOUR to 1c (%s)" % os.environ.get("HMS_CONF"),
                message=str(e),
            )
            print("Error: %s" % str(e))
