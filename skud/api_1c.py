import datetime

from service_1c.api_1c import API1CService

from .exceptions import ErrorSKUD


class API1CSKUD(object):
    """АПИ 1с для скуд"""

    ACTIVE_EMPLOYEES = "employees/allactive/"
    EMPLOYEES_FOR_DIRECTION = "employees/worktime/fact/"
    ZONES = "skud/zones"
    SEND_HOURS = "employees/worktime/fact/all/"

    @staticmethod
    def get_all_employees(day):
        """Получить активных сотрудников"""
        day = day.strftime("%Y%m%d")
        url = API1CSKUD.ACTIVE_EMPLOYEES + day
        res = API1CService.get_auth_1c(url)
        assert res, "No data %s" % url
        return res["data"], res.get("edit")

    @staticmethod
    def get_employees_for_direction(day, userid, direction):
        """Получить сотрудников по направлению"""
        day = day.strftime("%Y%m%d")
        url = "%s%s/%s/%s" % (API1CSKUD.EMPLOYEES_FOR_DIRECTION, userid, day, direction)
        res = API1CService.get_auth_1c(url)
        assert res, "No data %s" % url
        return res["mainstream"], res["data"], res["edit"]

    @staticmethod
    def get_zones():
        res = API1CService.get_auth_1c(API1CSKUD.ZONES)
        assert res, "No data %s" % API1CSKUD.ZONES
        return res["data"]

    @staticmethod
    def send_hours(day, data, **kwargs):
        """Отправить часы скуд в 1с"""
        if isinstance(day, datetime.datetime):
            day = day.strftime("%Y%m%d")
        url = API1CSKUD.SEND_HOURS + day
        res = API1CService.post_auth_1c(url, data=data, **kwargs)
        assert res, "No data %s" % url
        return res

    @staticmethod
    def send_confirmation(day, user_id, direction, data):
        day = day.strftime("%Y%m%d")
        url = "%s%s/%s/%s" % (
            API1CSKUD.EMPLOYEES_FOR_DIRECTION,
            user_id,
            day,
            direction,
        )
        res = API1CService.post_auth_1c(url, data=dict(data=[data]))
        if res["error"] is False:
            return True
        else:
            raise ErrorSKUD(message=res["mes"])
