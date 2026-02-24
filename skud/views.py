# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import logging
import functools
from multiprocessing import TimeoutError

from pymssql import DatabaseError

import datetime
import time

import sys

import mongoengine
from django.http import HttpResponse, Http404
from django.template.loader import render_to_string
from requests import ConnectTimeout
from rest_framework import viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.decorators import action
from rest_framework.response import Response

from rest_framework.permissions import AllowAny

from handler_sql.exceptions import HandlerSQLException
from .query_db import SkudSQL
from common.helpers import split_on
from skud.api_1c import API1CSKUD
from skud.exceptions import ErrorSKUD

from .models import Employee, Employees

from .serializers import (
    EmployeeSerializer,
    EmployeesHoursSerializer,
    EmployeesNameSerializer,
)

from .tasks import send_hours_task
from .forms import MySkudSearch, MySkudSearch_for_proxy
from django.shortcuts import render

logger = logging.getLogger(__name__)


def handler_error(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        try:
            return method(self, request)
        except (HandlerSQLException, AssertionError) as e:
            return Response(dict(error=True, message=e.message))
        except ConnectTimeout as e:
            return Response(dict(error=True, message=e.message.message))
        except TimeoutError:
            return Response(
                dict(error=True, message="Database connection timeout error")
            )
        except ErrorSKUD as e:
            return Response(dict(error=True, code=e.code, message=e.message))
        except DatabaseError as e:
            try:
                code, message = e.message
            except ValueError:
                try:
                    code, message = e.args
                except Exception:
                    message = e.message
                    code = None

            return Response(dict(error=True, code=code, message=message))
        except Exception:
            Employees().clear_cache()
            return method(self, request)

    return wrapper


class SKUDOrionView(viewsets.ViewSet):
    """
    Класс views для работы с базой СКУД Orion
    """

    authentication_classes = (TokenAuthentication,)
    db = SkudSQL()

    @action(detail=True)
    @handler_error
    def get_employee_by_name(self, request):
        """
        View для получения и сотрудников из СКУД orion по имени, фамилии и отчеству
        """
        employees_name = EmployeesNameSerializer(
            data=EmployeesNameSerializer.parse_query_params(request.query_params)
        )

        employees_name.is_valid(raise_exception=True)
        employees = self.db.get_employee_by_name_from_orion(
            dict(employees_name.validated_data)
        )
        return Response({"data": employees})


class SKUDViewSet(viewsets.ViewSet):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (AllowAny,)  # FIXME
    db = SkudSQL()

    @action(detail=True)
    @handler_error
    def set_proxy(self, request):
        """
        Изменяет прокси код у сотрудника
        """
        code = request.data.get("Code")
        proxy = request.data.get("Proxy")
        old_proxy = request.data.get("OldProxy")
        full_name = request.data.get("FullName")
        assert code and proxy and old_proxy, (
            "Отсутсвуют параметры 'Code' / 'Proxy' / 'OldProxy'"
        )
        Employee.objects.update_proxy(code, proxy, old_proxy, full_name)
        return Response(dict(success=True))

    @action(detail=True)
    @handler_error
    def send_confirmation(self, request):
        """
        Отправка подтверждения часов
        """
        user_id = request.COOKIES.get("userid") or request.data.get("user_id")
        direction = request.data.get("direction")
        code = request.data.get("code")
        day = request.data.get("day")
        vacation_code = request.data.get("scheduleCode")
        if vacation_code:
            vacation_code = int(vacation_code)
        vacation_text = request.data.get("scheduleText")

        night = (
            float(request.data.get("night"))
            if request.data.get("night") is not None
            else None
        )
        presence = (
            float(request.data.get("presence"))
            if request.data.get("presence") is not None
            else None
        )
        presence_view = request.data.get("presence_view")
        time_start = request.data.get("time_start")
        time_end = request.data.get("time_end")
        night_skud = request.data.get("NightSKUD")
        presence_skud = request.data.get("PresenceSKUD")

        deviations_code = request.data.get("deviations_code")
        if deviations_code:
            deviations_code = int(deviations_code)
        deviations_text = request.data.get("deviations_text", "")
        deviations_text.strip()

        assert user_id or direction or code, """
            Отсутсвуют параметры: (user_id & code & direction & day) &
            night | presence | presence_view | deviations_text 
            """
        try:
            day = datetime.datetime.strptime(day, "%Y-%m-%d")
        except (TypeError, ValueError):
            return Response(
                dict(error=True, message="Ошибка формата даты, пример: 2010-11-12")
            )

        try:
            employee = Employee.objects.get(code=code)
            begin = day.replace(hour=5)
            end = (begin + datetime.timedelta(days=1)).replace(hour=9)
            employee.set_period(begin, end)
        except (mongoengine.errors.DoesNotExist, AttributeError):
            pass

        not_presence = presence_view != "Я"

        if presence_view != "":
            time_start = (time_start, "0001-01-01T00:00")[not_presence]
            time_end = (time_end, "0001-01-01T00:00")[not_presence]
            presence = (presence, 0)[not_presence]

            data = dict(
                guid=code,
                Code=code,
                PresenceView=presence_view,
                TimeStart=time_start,
                TimeEnd=time_end,
            )

            if deviations_code is not None:
                data.update(deviationsCode=deviations_code)

            if deviations_text is not None:
                data.update(deviationsText=deviations_text)

            if presence is not None and not (presence == 0 and night):
                data.update(Presence=presence)

            if presence_skud is not None:
                data.update(PresenceSKUD=presence_skud)

            if night is not None:
                data.update(Night=night)

            if night_skud is not None:
                data.update(NightSKUD=night_skud)

            if vacation_code is not None:
                try:
                    data.update(scheduleCode=vacation_code)
                except ValueError:
                    pass

            if vacation_text is not None:
                try:
                    data.update(scheduleText=vacation_text)
                except ValueError:
                    pass

            API1CSKUD.send_confirmation(day, user_id, direction, data)
        else:
            API1CSKUD.send_confirmation(
                day, user_id, direction, data=dict(Code=code, Night=night)
            )
        employees = iter(
            Employees.objects.get_employees(day, [code], user_id, direction)
        )

        try:
            employee = next(employees)
        except StopIteration:
            raise ErrorSKUD(message="Сотрудник не найден")

        # send_hours_employee(
        #     day.strftime("%Y%m%d"), dict(data=[EmployeeHoursSerializer(employee).data])
        # )
        return Response(EmployeeSerializer(employee).data)

    @action(detail=True)
    @handler_error
    def get_hours(self, request):
        day = request.GET.get("day") or request.GET.get("begin")
        assert day, "Отсутсвуют параметр: day"
        try:
            day = datetime.datetime.strptime(day, "%Y-%m-%d")
        except (TypeError, ValueError):
            return Response(
                dict(error=True, message="Ошибка формата даты, пример: 2010-11-12")
            )

        employees = Employees.objects.get_all_employees(day)

        return Response(EmployeesHoursSerializer(employees).data)

    @action(detail=True)
    @handler_error
    def list_period_events(self, request):
        """
        Табель: все события события
        """
        begin = request.query_params.get("TimeStart")
        end = request.query_params.get("TimeEnd")
        card = request.query_params.get("CardNumber")

        assert begin and end and card, "No param: TimeStart or TimeEnd or CardNumber"

        data = self.db.list_period_events(begin, end, card)

        return Response(
            dict(mes=None, data=data, source=dict(card=card, dtbeg=begin, dtend=end))
        )

    @action(detail=True)
    @handler_error
    def get_all_proxy(self, request):
        """
        Все действия на за выбранный день
        """
        begin = request.GET.get("begin")
        end = request.GET.get("end")
        cards = request.GET.get("cards").split(",")
        assert begin and end, "Отсутсвуют параметры: 'begin' / 'end'"
        try:
            begin = datetime.datetime.strptime(begin, "%Y-%m-%dT%H:%M:%S")
            end = datetime.datetime.strptime(end, "%Y-%m-%dT%H:%M:%S")
        except (TypeError, ValueError):
            return Response(
                dict(
                    error=True,
                    message="Ошибка формата даты, пример: 2010-11-12T13:14:15",
                )
            )
        data = self.db.get_all_proxy(begin, end, cards)
        return Response(data)

    @action(detail=True)
    @handler_error
    def get_last_data(self, request):
        """
        Текущее состояние
        """
        proxies = request.GET.get("proxies")
        assert proxies, "No param: proxies"
        data = self.db.get_last_data(proxies)
        return Response(dict(data=data, mes=None))

    @action(detail=True)
    @handler_error
    def get_hours_for_direction(self, request):
        """
        Табель: Получить часы сотрудников по выбранному направлению
        """
        user_id = request.COOKIES.get("userid") or request.GET.get("user_id")
        day = request.GET.get("day") or request.GET.get("begin")
        direction_code = request.GET.get("direction")
        assert user_id and day and direction_code, "No param: user_id | day | direction"

        try:
            if day.__len__() > 10:
                day = day[:10]
            day = datetime.datetime.strptime(day, "%Y-%m-%d")
        except (TypeError, ValueError):
            return Response(
                dict(error=True, message="Ошибка формата даты, пример: 2010-11-12")
            )
        employees, edit = Employees.objects.get_employees_for_direction(
            day, user_id, direction_code
        )

        return Response(
            {
                "edit": edit,
                "data": [EmployeeSerializer(employee).data for employee in employees],
            }
        )

    @action(detail=True)
    @handler_error
    def list_doors(self, request):
        """
        Список контроллеров SKUD
        """
        data = self.db.list_doors()
        html = render_to_string("list_doors.html", dict(data=data))
        return HttpResponse(html)

    @action(detail=True)
    @handler_error
    def list_proxy(self, request):
        """
        Таблица прокси-карт сотрудников
        """
        form = MySkudSearch_for_proxy
        page = int(request.GET.get("page", "1"))
        data = self.db.list_proxy()
        if len(data) > 50:
            _data = split_on(data, 50)
            try:
                data = _data[page - 1 if page > 1 else 0]
                count = len(_data)
            except IndexError:
                raise Http404()
            html = render_to_string(
                "list_proxy.html",
                dict(
                    data=data,
                    next_page=page + 1,
                    iter_count_pages=range(1, count + 1),
                    count_pages=count,
                    prev_page=(None, page - 1)[page > 1],
                    form=form,
                ),
            )
        else:
            raise Http404()
        return HttpResponse(html)

    @action(detail=True)
    def autocomplete(self, request):
        day = request.GET.get("date")
        send_hours_task.delay(day=day)
        return Response(dict(error=False, message="Running autocomplete task"))

    @action(detail=True)
    def clear_cache(self, request):
        Employees().clear_cache()
        return Response(dict(susscess=True, message="Cache cleared!"))

    @action(detail=True)
    @handler_error
    def get_skud_events_time(self, request):
        """
        Получить все события за промежуток времени
        """
        card = request.GET.get("card")
        date_from = request.GET.get("date_from")
        date_to = request.GET.get("date_to")
        family = request.GET.get("family")

        assert date_from and date_to, "Отсутсвуют параметры: 'begin' / 'end'"
        try:
            date_from = datetime.datetime.strptime(date_from, "%Y-%m-%d %H:%M:%S")
            date_to = datetime.datetime.strptime(date_to, "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            return Response(
                dict(
                    error=True,
                    message="Ошибка формата даты, пример: 2010-11-25 13:14:15",
                )
            )
        if card == "":
            card = " "
        if family == "":
            family = " "
        data = self.db.get_event_time(card, date_from, date_to, family)
        date_two = None
        date_one = None
        code_start = [590152, 590144, 7, 64] if not self.db.is_orion else [1]
        code_end = [590153, 590145, 8, 65] if not self.db.is_orion else [2]
        try:
            for i in range(sys.maxint):
                if data[i]["EventCode"] in code_start:
                    date_two = datetime.datetime.strptime(
                        str(data[i]["TimeEntry"]), "%Y-%m-%d %H:%M:%S"
                    )
                    break
            for j in range(1, sys.maxint):
                if data[-j]["EventCode"] in code_end:
                    date_one = datetime.datetime.strptime(
                        str(data[-j]["TimeEntry"]), "%Y-%m-%d %H:%M:%S"
                    )
                    break
            d1_ts = time.mktime(date_one.timetuple())
            d2_ts = time.mktime(date_two.timetuple())
            time_dif = (d1_ts - d2_ts) / 60 / 60
            if time_dif < 1:
                time_dif = float((d1_ts - d2_ts) / 60 / 60)
                time_dif = round(time_dif, 1)
            else:
                time_dif = int((d1_ts - d2_ts) / 60 / 60)
            return render(
                request, "applications.html", {"form": data, "date": time_dif}
            )
        except Exception:
            return render(request, "applications.html", {"form": data})

    def skud_form(self, request):
        """
        Функция для рендеринга формы
        """
        nameform = MySkudSearch
        return render(request, "start_page.html", {"form": nameform})

    def get_skud_list_proxy_name(self, request):
        """
        Поиск по имени и фамилии
        """
        card = request.GET.get("card")
        last_name = request.GET.get("family")
        if card == "":
            card = " "
        if last_name == "":
            last_name = " "
        data = self.db.list_proxy_search_result(last_name, card)
        return render(request, "search_result.html", {"form": data})

    def get_guest(self, request):
        num = request.GET.get("num")
        data = self.db.get_all_guest(num)
        return Response(data)

    def get_skud_version(self, request):
        return Response({"data": {"skudVersion": self.db.scud_version}, "error": 0})
