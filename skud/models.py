import bisect
import datetime
import hashlib
from collections import defaultdict
from itertools import chain
from typing import Iterator, Any

import mongoengine
from decimal import Decimal

from django.core.cache import cache
from enum import Enum

from handler_sql.base_handler_sql import profiler
from skud.api_1c import API1CSKUD
from skud.exceptions import ErrorSKUD, MessagesError
from skud.query_db import SkudSQL
from deepdiff import DeepDiff
import simplejson as json

from constance import config


class EventType(Enum):
    COME = 1
    LEAVE = 2

    def __eq__(self, other):
        return self.name == other


class SKUDDaemonInfo(object):
    instance = None

    def __new__(cls):
        SKUDDaemonInfo.instance = SKUDDaemonInfo.__SKUDDaemonInfo.objects.first()
        if not SKUDDaemonInfo.instance:
            SKUDDaemonInfo.instance = SKUDDaemonInfo.__SKUDDaemonInfo.objects.create()
        return SKUDDaemonInfo.instance

    def __del__(self):
        self.instance = None

    class __SKUDDaemonInfo(mongoengine.Document):
        send_error = mongoengine.ListField(mongoengine.StringField())
        complete_dates = mongoengine.ListField(mongoengine.StringField())
        meta = {"collection": "skud_daemon_info"}

    objects = __SKUDDaemonInfo.objects  # type: ignore[attr-defined]
    _fields = __SKUDDaemonInfo._fields  # type: ignore[attr-defined]
    _meta = __SKUDDaemonInfo._meta  # type: ignore[attr-defined]
    _fields_ordered = __SKUDDaemonInfo._fields_ordered  # type: ignore[attr-defined]


class ZoneManager(mongoengine.QuerySet):
    """Менджер запросов для зоны прокси"""

    def create_or_update(self, **kwargs):
        zone = Zone.objects(
            code=kwargs["code"],
        ).first() or Zone(
            code=kwargs["code"],
        )
        if kwargs.get("controllers"):
            zone.controllers.update(kwargs.get("controllers"))
        zone.name = kwargs["name"]
        zone.save()
        return zone


class Zone(mongoengine.Document):
    """Зона прокси"""

    code = mongoengine.StringField()
    name = mongoengine.StringField()
    controllers = mongoengine.DictField()
    meta = {"strict": False, "queryset_class": ZoneManager, "collection": "skud_zone"}


class DirectionManager(mongoengine.QuerySet):
    def create_or_update(self, **kwargs):
        direction = Direction.objects(code=kwargs["code"]).first() or Direction(
            code=kwargs["code"]
        )
        direction.name = kwargs["name"]
        direction.save()
        return direction


class Direction(mongoengine.Document):
    """Направление"""

    name = mongoengine.StringField()
    code = mongoengine.StringField(required=True)
    meta = {
        "strict": False,
        "queryset_class": DirectionManager,
        "collection": "skud_direction",
    }


class RunTime(mongoengine.EmbeddedDocument):
    """Время использования прокси карты"""

    ENTER = 1 if config.SKUD_VERSION == "orion" else 11
    OUT = 2 if config.SKUD_VERSION == "orion" else 12

    EVENTS = (
        (ENTER, "Вошел"),
        (OUT, "Вышел"),
    )

    controller_id = mongoengine.StringField()
    event = mongoengine.IntField(choices=EVENTS, required=True)
    time_entry = mongoengine.DateTimeField(default=datetime.datetime.now())
    zone = mongoengine.ReferenceField(Zone)
    meta = {"strict": False, "collection": "skud_run_time"}

    def __hash__(self):
        return hash("{0}{1}{2}".format(self.event, self.time_entry, self.zone))

    # def __cmp__(self, other):
    #     if self.time_entry < other.time_entry:
    #         return -1
    #     elif self.time_entry > other.time_entry:
    #         return 1
    #     else:
    #         ev_id = getattr(self, 'ev_id')
    #         if ev_id:
    #             if ev_id < getattr(other, 'ev_id'):
    #                 return -1
    #             elif ev_id > getattr(other, 'ev_id'):
    #                 return 1
    #         return 0

    def __eq__(self, other):
        return self.time_entry == other.time_entry and getattr(
            self, "ev_id"
        ) == getattr(other, "ev_id")

    def __lt__(self, other):
        return self.time_entry < other.time_entry or (
            self.time_entry == other.time_entry
            and getattr(self, "ev_id", 0) < getattr(other, "ev_id", 0)
        )

    def __gt__(self, other):
        return self.time_entry > other.time_entry or (
            self.time_entry == other.time_entry
            and getattr(self, "ev_id", 0) > getattr(other, "ev_id", 0)
        )


class Schedule(mongoengine.EmbeddedDocument):
    """Employee schedule"""

    time_start = mongoengine.DateTimeField()  # Начало рабочего дня
    time_end = mongoengine.DateTimeField()  # Конец рабочего дня
    time_edit = mongoengine.DateTimeField()
    yesterday_time_end = mongoengine.DateTimeField()
    zones = mongoengine.ListField(mongoengine.ReferenceField(Zone))
    run_times = mongoengine.ListField(mongoengine.EmbeddedDocumentField(RunTime))
    night = mongoengine.DecimalField(default=Decimal("0.0"))
    presence = mongoengine.DecimalField(default=Decimal("0.0"))
    presence_view = mongoengine.StringField()
    events = mongoengine.ListField(mongoengine.DictField())
    period = mongoengine.ListField()
    hours = mongoengine.DecimalField(default=Decimal("0.0"))
    calculate_day = mongoengine.DecimalField(default=Decimal("0.0"))
    calculate_night = mongoengine.DecimalField(default=Decimal("0.0"))

    hash_period = mongoengine.IntField()

    meta = {"strict": False, "collection": "skud_schedule"}

    def update(self, **kwargs):
        for k, v in list(kwargs.items()):
            if hasattr(self, k):
                setattr(self, k, v)

    def calculate_hours(self):
        # self.hours = round(sum([e['time'] for e in self.events if e['work_zone']]), 2)
        self.calculate_day, self.calculate_night = self.get_shift_day_night()
        self.hours = round(self.calculate_day + self.calculate_night, 2)

    def get_shift_day_night(self):
        night = 0
        day = 0
        for event in self.events:
            if not event["work_zone"]:
                continue
            if (
                event["enter"].hour >= 21
                or self.events[0]["enter"].date() < event["out"].date()
            ):
                night += event["time"]
            else:
                day += event["time"]
        return round(day, 2), round(night, 2)

    def group_run_times_by_zones(self, period, employee):
        # Group events by zones
        # parts2 - if exist LEAVE and COME event
        # parts1 - for people which skip controllers (LEAVE and COME)
        parts1, parts2 = {}, {}
        # key1 for parts1, accordingly key2 for parts2
        # key need separation events part on schedules
        key1 = key2 = i = 0
        # i - current event index, j - next event index
        j = 1
        # Count schedules in runtimes
        count_schedules = 0
        # Last part_key from parts2(see parts2)
        last_normal_part_key = 0

        flag_come = flag_leave = False
        zones_code = [z.code for z in self.zones]
        len_run_times = len(self.run_times)
        begin, end = period
        tmp_flag_leave = False

        def is_exists_leave_event(index):
            leaves = list(
                filter(
                    lambda x: x.zone.controllers[x.controller_id]["location"]
                    == EventType.LEAVE,
                    self.run_times[index:],
                )
            )
            return bool(leaves)

        while i < len_run_times:
            run_time = self.run_times[i]
            zone_location = run_time.zone.controllers[run_time.controller_id][
                "location"
            ]
            part = dict(
                zone_code=run_time.zone.code,
                zone_name=run_time.zone.name,
                work_zone=run_time.zone.code in zones_code,
                time=0,
            )
            tmp_flag_leave = False
            if zone_location == EventType.LEAVE and (
                j == len(self.run_times)
                or j < len(self.run_times)
                and (self.run_times[j].time_entry - run_time.time_entry)
                > datetime.timedelta(hours=3)
            ):
                tmp_flag_leave = True
                flag_leave = True
                if len(self.run_times) > j:
                    count_schedules += 1
                    last_normal_part_key = key2 + 1

            try:
                if (
                    self.run_times[j].event == run_time.event
                    and self.run_times[j].controller_id == run_time.controller_id
                    and (self.run_times[j].time_entry - run_time.time_entry)
                    < datetime.timedelta(minutes=2)
                ):
                    # skip the some event
                    i += 1
                    j += 1
                    continue
                _time_end = self.run_times[j].time_entry
                _time_start = run_time.time_entry
            except IndexError:
                break

            if not flag_come and zone_location == EventType.COME:
                flag_come = True

            _time = round(float((_time_end - _time_start).seconds) / 60 / 60, 2)

            part.update(time=_time, enter=_time_start, out=_time_end)

            if flag_come:
                if tmp_flag_leave and key2 == len(parts2) - 1:
                    key2 += 1
                else:
                    try:
                        parts2[key2][0].append(part)
                        parts2[key2][1] += _time
                    except KeyError:
                        parts2[key2] = [[part], _time]

            if not flag_leave:
                if (
                    self.run_times[j].time_entry - run_time.time_entry
                ) > datetime.timedelta(hours=7) and not is_exists_leave_event(i):
                    key1 += 1
                else:
                    try:
                        parts1[key1][0].append(part)
                        parts1[key1][1] += _time
                    except KeyError:
                        parts1[key1] = [[part], _time]
            i += 1
            j += 1

        if parts2 and count_schedules > 1:
            # if two change of in one day the combine
            events = []
            if (
                parts2[last_normal_part_key - 1][0][0]["enter"].date()
                > parts2[0][0][0]["enter"].date()
            ):
                # Delete events of next day
                last_normal_part_key -= 1
            s = 0
            if (
                parts2[0][0][0]["enter"].date() == parts2[0][0][-1]["out"].date()
                and parts2[0][0][-1]["out"].hour < 9
            ):
                # Deletes first part if it's a watch from another shift.
                s = 1
            for i in range(s, last_normal_part_key):
                events.extend(parts2[i][0])
        else:
            try:
                # select events, which have more hours
                if not (flag_come and flag_leave):
                    parts = list(parts1.values())
                else:
                    parts = list(parts2.values())
                events = sorted(parts, key=lambda x: x[1])[-1][0]
            except IndexError:
                events = []
        if (
            events
            and events[0]["enter"].date() == events[-1]["out"].date()
            and begin.date() < events[0]["enter"].date()
        ):
            # delete events if they are not included in the selected day
            events = []
        self.events = events

    def __getattr__(self, item):
        return self.__dict__.get(item)

    def __hash__(self):
        return self.hash_period


class EmployeeManager(mongoengine.QuerySet):
    """Менеджер запросов для сотрудников"""

    def create_or_update(self, **kwargs):
        """Создать/обновить сотрудника"""
        employee = Employee.objects(code=kwargs["code"]).first() or Employee(
            code=kwargs["code"]
        )
        del kwargs["code"]

        if employee.proxy and employee.proxy != kwargs["proxy"]:
            kwargs["old_proxy"] = employee.old_proxy
            kwargs["old_proxy"].append((datetime.datetime.now(), employee.proxy))

        for k, v in kwargs.items():
            if hasattr(employee, k):
                setattr(employee, k, v)
        employee.save()
        return employee

    def update_proxy(self, code, proxy, old_proxy, full_name):
        employee = Employee.objects(code=code).first() or Employee.objects.create(
            code=code, full_name=full_name
        )
        _old_proxy = employee.old_proxy
        _old_proxy.append((datetime.datetime.now(), str(int(old_proxy, 16))))
        employee.modify(proxy=str(int(proxy, 16)), old_proxy=_old_proxy)


class Employee(mongoengine.Document):
    """Сотрудник"""

    code = mongoengine.StringField(unicue=True, required=True)
    name = mongoengine.StringField()
    full_name = mongoengine.StringField()
    proxy = mongoengine.StringField()
    old_proxy = mongoengine.ListField()
    direction = mongoengine.ReferenceField(Direction)
    post = mongoengine.StringField()
    schedules = mongoengine.MapField(mongoengine.EmbeddedDocumentField(Schedule))
    extra_work = mongoengine.BooleanField(default=False)
    female = mongoengine.BooleanField(default=False)
    verif_day = mongoengine.BooleanField(default=False)
    verif_night = mongoengine.BooleanField(default=False)
    lunch_time = mongoengine.IntField(default=0)
    current_schedule = None
    period = ()

    meta = {
        "strict": False,
        "queryset_class": EmployeeManager,
        "collection": "skud_employee",
    }

    @staticmethod
    def get_key_period(period):
        return "".join([dt.strftime("%Y-%m-%dT%H:%M:%S") for dt in period])

    def get_current_schedule(self):
        key_period = self.get_key_period(self.period)
        schedule = self.schedules.get(key_period)

        if not schedule.time_start:
            # Если у текущего сотрудника нет расписания, то
            # Ищем его в другом направлении
            employees = Employee.objects(
                proxy=self.proxy,
                code__ne=self.code,
                schedules__exists=key_period,
            )
            begin, end = self.period
            if list(
                filter(
                    lambda x: (
                        x.schedules.get(key_period)
                        and x.schedules[key_period].time_start
                        and x.schedules[key_period].time_start >= begin
                        and x.schedules[key_period].time_end <= end
                    ),
                    employees,
                )
            ):
                # Если нашли, у текущего обнуляем события в расписании
                schedule.events = []

        schedule.calculate_hours()
        return schedule

    def set_current_schedule(self, schedule):
        self.schedules[self.get_key_period(self.period)] = schedule

    def set_period(self, begin, end):
        self.period = begin, end
        self.current_schedule = self.get_current_schedule()

    def get_proxy_in_period(self, begin, end):
        if self.old_proxy:
            old_proxy = min(self.old_proxy, key=lambda x: abs(x[0] - end))
            if old_proxy and end.date() <= old_proxy[0].date():
                return old_proxy[1]
        return None


class EmployeesManager(mongoengine.QuerySet):
    def get_all_employees(self, day):
        employees = Employees()
        employees.init_data(day)
        return employees

    def get_employees_for_direction(self, day, user_id, direction_code):
        data = dict(
            day=day,
            user_id=user_id,
            direction_code=direction_code,
        )
        employees = Employees()
        edit = employees.init_data(**data)
        return employees, edit

    def get_employees(self, day, employees_uid, user_id, direction_code):
        employees = Employees()
        employees.get_employees(day, employees_uid, user_id, direction_code)
        return employees

    def create(self):
        return Employees()


class Employees(object):
    """Employees singleton"""

    instance = None

    def __new__(cls):
        cls.instance = cls._Employees.objects.first()

        if not cls.instance:
            cls.instance = cls._Employees()
            cls.instance.save()

        return cls.instance

    def __getattr__(self, name):
        return getattr(self.instance, name)

    def __setattr__(self, name, value):
        return setattr(self.instance, name, value)

    def __del__(self):
        self.instance = None

    class _Employees(mongoengine.Document):
        __api_1c = API1CSKUD
        __skud_sql = SkudSQL()

        index = 0
        last_update_cache = mongoengine.DateTimeField(default=datetime.datetime.now())
        cache_time_life = 60 * 30
        cache_info = mongoengine.DictField()
        periods = mongoengine.ListField(mongoengine.StringField())
        current_period = ()
        entry_codes = (1,) if __skud_sql.is_orion else (7, 64, 590152, 590144)
        raw_data_for_employees = mongoengine.DictField()

        meta = {
            "collection": "skud_employees",
            "queryset_class": EmployeesManager,
            "strict": False,
        }

        employees: Iterator[Any] = iter([])

        def get_period(self, day):
            begin = day.replace(hour=5, minute=0, second=0)
            end = (begin + datetime.timedelta(days=1)).replace(
                hour=9, minute=0, second=0
            )
            return begin, end

        @profiler
        def get_employees(self, day, employees_uid, user_id=None, direction_code=None):
            """get employees, no cache"""
            begin, end = self.get_period(day)

            if end - datetime.timedelta(hours=2) > datetime.datetime.now():
                raise ErrorSKUD(code=MessagesError.ERROR_PERIOD)

            direction_name, _employees, edit = self.__get_employees_for_direction(
                begin, user_id, direction_code
            )
            direction = dict(name=direction_name, code=direction_code)

            employees, cards = [], []

            for employee in _employees:
                if employee["Code"] in employees_uid:
                    employees.append(employee)
                    cards.append(employee["Proxy"].zfill(8))

            movements = self.__get_movements(begin, end, cards)
            self.create_or_update_employees(employees, movements, begin, end, direction)

            def employee_generator():
                for employee in Employee.objects(code__in=employees_uid):
                    employee.set_period(begin, end)
                    yield employee

            self.employees = employee_generator()

        @profiler
        def init_data(self, day, user_id=None, direction_code=None):
            """Initial employees"""

            begin, end = self.get_period(day)
            self.current_period = begin, end

            if end - datetime.timedelta(hours=2) > datetime.datetime.now():
                raise ErrorSKUD(code=MessagesError.ERROR_PERIOD)

            is_active = not (user_id and direction_code)

            option = ("direction", "active")[is_active]

            period = "%s:%s-%s" % (
                option,
                begin.strftime("%Y-%m-%d %H:%M"),
                end.strftime("%Y-%m-%d %H:%M"),
            )

            direction = None

            if not is_active:
                direction_name, employees, edit = self.__get_employees_for_direction(
                    begin, user_id, direction_code
                )
                direction = dict(name=direction_name, code=direction_code)
            else:
                employees, edit = self.__get_all_employees(begin)

            _hash = hashlib.md5(employees.__str__().encode("utf-8")).hexdigest()
            period_hash = hashlib.md5(period.encode("utf-8")).hexdigest()
            employees_code = [x["Code"] for x in employees]
            employees_dict = {x["Code"]: x for x in employees}

            if self.is_update_cache(_hash, period_hash):
                raw_data = self.raw_data_for_employees.get(period_hash)

                if raw_data:
                    fnd_empl = self.find_edit_employees(json.loads(raw_data), employees)
                    employees = fnd_empl or employees
                proxies = [x.get("Proxy") for x in employees if x.get("Proxy")]
                if not self.__skud_sql.is_orion:
                    proxies = [x.zfill(8) for x in proxies]

                cards = self.find_old_proxy(proxies, (begin, end))

                movements = self.__get_movements(begin, end, cards)
                self.create_or_update_employees(
                    employees, movements, begin, end, direction
                )
                periods = [period]
                periods.extend(self.periods)

                self.cache_info[period_hash] = _hash
                self.raw_data_for_employees[period_hash] = json.dumps(employees)

                self.modify(
                    periods=periods,
                    raw_data_for_employees=self.raw_data_for_employees,
                    cache_info=self.cache_info,
                )

            _employees = Employee.objects(code__in=employees_code)

            def employees_generator():
                for employee in _employees:
                    try:
                        employee.modify(
                            verif_day=employees_dict.get(employee.code)["verifDay"],
                            verif_night=employees_dict.get(employee.code)["verifNight"],
                        )
                    except KeyError:
                        pass
                    employee.set_period(*self.current_period)
                    if (
                        not is_active
                        or is_active
                        and employee.current_schedule.hours > 0
                    ):
                        yield employee

            self.employees = employees_generator()
            return edit

        def find_old_proxy(self, cards, period):
            employees = Employee.objects(
                proxy__in=[
                    str(c) if self.__skud_sql.is_orion else str(int(c, 16))
                    for c in cards
                ],
                old_proxy__ne=[],
            )
            _cards = []
            _cards.extend(cards)
            if employees:
                for card in cards:
                    for empl in employees:
                        employee_proxy = (
                            empl.proxy
                            if self.__skud_sql.is_orion
                            else hex(int(empl.proxy)).upper()[2:]
                        )
                        if employee_proxy in card:
                            old_proxy = empl.get_proxy_in_period(*period)
                            if old_proxy:
                                old_proxy = (
                                    employee_proxy
                                    if self.__skud_sql.is_orion
                                    else employee_proxy.zfill(8)
                                )
                                _cards.append(old_proxy)
            return cards

        def is_update_cache(self, _hash, key):
            """check to update the cache"""
            if _hash != self.cache_info.get(key):
                return True
            return False

        def clear_cache(self):
            """Clear cache"""
            Employee.objects.update(schedules={})
            list(
                map(
                    lambda x: self.cache_info.pop(x, None), list(self.cache_info.keys())
                )
            )
            list(
                map(
                    lambda x: self.raw_data_for_employees.pop(x, None),
                    list(self.raw_data_for_employees.keys()),
                )
            )
            Zone.objects().delete()
            cache.clear()
            self.save()

        def __iter__(self):
            return self

        def __next__(self):
            try:
                return next(self.employees)
            except AttributeError:
                raise StopIteration()

        def find_edit_employees(self, old_employees, new_employees):
            employees = []
            index_del_employee = None
            for old_employee in old_employees:
                if index_del_employee is not None:
                    new_employees.pop(index_del_employee)
                for index in range(0, new_employees.__len__()):
                    new_employee = new_employees[index]
                    if new_employee["Code"] == old_employee["Code"]:
                        index_del_employee = index
                        if DeepDiff(old_employee, new_employee):
                            employees.append(new_employee)
            return employees

        @profiler
        def create_or_update_employees(
            self, employees, movements, begin, end, direction=None
        ):
            """Create or update employees"""
            _zones_all = Zone.objects()

            def set_employee(_employee):
                try:
                    proxy = (
                        str(_employee.get("Proxy"))
                        if self.__skud_sql.is_orion
                        else str(int(_employee.get("Proxy"), 16))
                    )
                except ValueError:
                    proxy = None

                data = dict(
                    code=_employee.get("Code"),
                    name=_employee.get("Name"),
                    proxy=proxy,
                    full_name=_employee.get("FullName"),
                    post=_employee.get("post") or _employee.get("Position"),
                    extra_work=bool(_employee.get("ExtraWork")),
                    female=bool(_employee.get("Female")),
                    verif_day=bool(_employee.get("verifDay")),
                    verif_night=bool(_employee.get("verifNight")),
                    lunch_time=int(_employee.get("lunchTime")),
                )

                if direction:
                    _direction = Direction.objects.create_or_update(**direction)

                else:
                    _direction = Direction.objects.create_or_update(
                        name=_employee.get("Direction"),
                        code=_employee.get("DirectionCode"),
                    )

                data.update(direction=_direction)

                employee = Employee.objects.create_or_update(**data)

                time_start = datetime.datetime.strptime(
                    _employee["TimeStart"], "%Y-%m-%dT%H:%M:%S"
                )
                time_end = datetime.datetime.strptime(
                    _employee["TimeEnd"], "%Y-%m-%dT%H:%M:%S"
                )

                night = (Decimal(_employee.get("Night", "0.0")),)
                presence = (Decimal(_employee.get("Presence", "0.0")),)
                key_period = employee.get_key_period((begin, end))

                _schedule_data = dict(
                    night=night,
                    presence=presence,
                    # yesterday_time_end=last_events.get(proxy)
                )

                if _employee.get("PresenceView"):
                    _schedule_data.update(
                        dict(presence_view=_employee.get("PresenceView"))
                    )

                if _employee.get("TimeEdit"):
                    time_edit = datetime.datetime.strptime(
                        _employee["TimeEdit"], "%Y-%m-%dT%H:%M:%S"
                    )
                    _schedule_data.update(time_edit=time_edit)

                schedule = Schedule(
                    time_start=(None, time_start)[time_start.year > 2000],
                    time_end=(None, time_end)[time_end.year > 2000],
                    **_schedule_data,
                )

                schedule.run_times = []

                _zone_codes = list(map(lambda x: x["zoneCode"], _employee["Zones"]))

                for _zone in _zones_all:
                    if _zone.code in _zone_codes:
                        schedule.zones.append(_zone)

                schedule.zones = list(set(schedule.zones))

                proxies = [employee.proxy]
                old_proxy = employee.get_proxy_in_period(begin, end)

                if old_proxy:
                    proxies.append(old_proxy)

                if not employee.schedules.get(key_period):
                    schedule.run_times = []
                    counter = 0
                    for proxy in set(proxies):
                        try:
                            counter += 1
                            schedule.run_times.extend(movements[proxy])
                        except KeyError:
                            continue
                    if counter > 1:
                        schedule.run_times = sorted(list(set(schedule.run_times)))

                    schedule.group_run_times_by_zones((begin, end), employee)

                else:
                    schedule.run_times = employee.schedules[key_period].run_times
                    schedule.events = employee.schedules[key_period].events

                employee.schedules[key_period] = schedule
                employee.save()

            #  with ProcessingPool(ncpus=1) as pool:
            list(map(set_employee, chain(employees)))

        @profiler
        def __get_movements(self, begin, end, cards=None):
            """
            Collect movements from skud
            :return {proxy:[event, zone, controller_id, time_entry]}
            """
            _data = self.__skud_sql.get_events(begin, end, cards)

            _zones = self.__get_zones()
            movements = defaultdict(list)

            def get_movement(item):
                event = (RunTime.OUT, RunTime.ENTER)[
                    item["EventCode"] in self.entry_codes
                ]
                try:
                    proxy = (
                        str(item["LogCard"])
                        if self.__skud_sql.is_orion
                        else str(int(item["LogCard"], 16))
                    )
                except TypeError:
                    return

                controller_id = str(item["ZoneCode"])

                try:
                    zone = list(
                        filter(
                            lambda x: x.controllers.get(controller_id, dict()).get(
                                "event"
                            )
                            == event,
                            _zones,
                        )
                    )[0]
                except IndexError:
                    return

                runtime = run_time = RunTime(
                    event=event,
                    time_entry=item["TimeEntry"],
                    controller_id=controller_id,
                    zone=zone,
                )

                run_time.ev_id = item.get(
                    "EventId"
                )  # BugFix for codos, because the time_entry field has no seconds
                bisect.insort_right(movements[proxy], runtime)

            list(map(get_movement, _data))
            return movements

        @profiler
        def __get_zones(self):
            """
            :Collect zones from 1c
            :return: list(Zone)
            """
            try:
                _zones = self.__api_1c.get_zones()
                for item in _zones:
                    controller_id = str(item["controllerID"])
                    controllers = {
                        controller_id: dict(
                            event=(RunTime.OUT, RunTime.ENTER)[
                                item["eventID"] in self.entry_codes
                            ],
                            location=item["eventName"],
                        )
                    }
                    Zone.objects.create_or_update(
                        name=item["zoneName"],
                        code=str(item["zoneCode"]),
                        controllers=controllers,
                    )
                return Zone.objects.all()
            except KeyError:
                raise ErrorSKUD(code=MessagesError.ERROR_GET_ZONES)

        def __get_employees_for_direction(self, day, userid, direction):
            try:
                return self.__api_1c.get_employees_for_direction(day, userid, direction)
            except KeyError:
                raise ErrorSKUD(code=MessagesError.ERROR_GET_EMPLOYEES_FOR_DIRECTION)

        def __get_all_employees(self, day):
            try:
                return self.__api_1c.get_all_employees(day)
            except KeyError:
                raise ErrorSKUD(code=MessagesError.ERROR_GET_ALL_EMPLOYEES)

        def __get_last_event(self, begin, end, cards):
            return self.__skud_sql.last_event(begin, end, cards)

    objects = _Employees.objects  # type: ignore[attr-defined]
    _fields = _Employees._fields  # type: ignore[attr-defined]
    _meta = _Employees._meta  # type: ignore[attr-defined]
    _fields_ordered = _Employees._fields_ordered  # type: ignore[attr-defined]


_Employees = Employees._Employees
