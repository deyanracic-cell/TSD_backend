import os

import datetime

from handler_sql.mssql_handler_sql import MSSQLHandlerSQL
from nevada.settings import TIME_ZONE
from constance import config
from typing import Union, List

import pytz


class SkudSQL(object):
    path_sql = ""
    config = None
    scud_version = None

    timezone_offset = (
        datetime.datetime.now(pytz.timezone(TIME_ZONE)).utcoffset()
        or datetime.timedelta()
    ).total_seconds()

    def __init__(self):
        self.scud_version = config.SKUD_VERSION
        self.path_sql = os.path.join(
            os.path.dirname(__file__), os.path.join("sql", self.scud_version)
        )

        self.is_parsec = config.SKUD_VERSION == "parsec"
        self.is_codos = config.SKUD_VERSION == "codos"
        self.is_parsec3 = config.SKUD_VERSION == "parsec3"
        self.is_orion = config.SKUD_VERSION == "orion"

        self.config = dict(
            server=config.SKUD_SERVER,
            user=config.SKUD_USER,
            password=config.SKUD_PASSWORD,
            database=config.SKUD_DATABASE,
        )

    def list_period_events(self, begin, end, card):
        if self.is_parsec:
            card = self.prepare_card(card)

        replace_data = dict(card=card, dtbeg=begin, dtend=end)

        data = self.exec_sql("period_events.sql", replace_data)
        return data

    def last_event(self, begin, end, cards):
        """Последнее событие"""
        if self.is_parsec:
            cards = self.prepare_card(cards).split(",")
        cards = (str(x) for x in cards if x)

        if self.is_parsec3:
            begin -= datetime.timedelta(seconds=self.timezone_offset)
            end -= datetime.timedelta(seconds=self.timezone_offset)

        data = self.exec_sql(
            file_name="last_event.sql",
            replace_data=dict(date_from=begin, date_to=end, cards=cards),
        )
        events = {}
        for item in data:
            proxy = str(item["LogCard"])
            if True in [self.is_codos, self.is_parsec3, self.is_orion]:
                proxy = str(int(proxy, 16))
            if self.is_parsec3:
                item["TimeEntry"] += datetime.timedelta(seconds=self.timezone_offset)
            events[proxy] = item["TimeEntry"]

        return events

    def list_doors(self):
        data = self.exec_sql(file_name="list_doors.sql")
        return data

    def list_proxy(self):
        data = self.exec_sql(file_name="list_proxy.sql") or []
        for item in data:
            if item.get("Card10"):
                item["Card16"] = self.real_card(str(item["Card10"]))
        return data

    def get_events(self, begin, end, cards=None):
        """Получить все активные прокси за период"""

        if self.is_parsec3:
            begin -= datetime.timedelta(seconds=self.timezone_offset)
            end -= datetime.timedelta(seconds=self.timezone_offset)
        if cards:
            if self.is_parsec:
                cards = self.prepare_card(cards).split(",")
            data = self.exec_sql(
                file_name="events_on_proxy.sql",
                replace_data=dict(start_date=begin, end_date=end, cards=cards),
            )
        else:
            data = self.exec_sql(
                file_name="all_proxy.sql",
                replace_data=dict(end_date=end, start_date=begin),
            )

        def iter_events():
            for item in data:
                if self.is_parsec:
                    if item.get("LogCard"):
                        item["LogCard"] = self.real_card(str(item["LogCard"]))
                if self.is_parsec3:
                    item["TimeEntry"] += datetime.timedelta(
                        seconds=self.timezone_offset
                    )
                yield item

        return iter_events()

    def get_last_data(self, cards):
        if self.is_parsec:
            cards = self.prepare_card(cards)
        if isinstance(cards, str):
            cards = cards.split(",")
        data = self.exec_sql(file_name="last_data.sql", replace_data=dict(cards=cards))
        _data = {}
        for item in data:
            if (
                not _data.get(item["cardNo"])
                or _data[item["cardNo"]]["TDT"] < item["TDT"]
            ):
                _data[item["cardNo"]] = item
        data = list(_data.values())
        for item in data:
            item["TDT"] = item["TDT"].strftime("%Y-%m-%dT%H:%M:%S")
            if isinstance(item.get("cardNo"), str):
                item["cardNo"] = int(self.prepare_card(item.get("cardNo")))
        return data

    def __getattr__(self, item):
        return getattr(self, item)

    def exec_sql(self, file_name=None, replace_data=None, path_sql=None, sql=None):
        with MSSQLHandlerSQL(
            config=self.config, path_sql=path_sql or self.path_sql
        ) as db:
            return db.exec_sql(file_name=file_name, replace_data=replace_data, sql=sql)

    def is_valid_hex(self, value: Union[str, List[str]]) -> bool:
        try:
            if isinstance(value, str):
                # Проверяем одну строку
                int(value, 16)
                return True
            elif isinstance(value, list):
                # Проверяем каждый элемент массива
                return all(int(item, 16) for item in value)
            return False  # Если это ни строка, ни список
        except (ValueError, TypeError):
            return False

    def prepare_card(self, cards):
        """
        Создание строки из номеров card, перевод числа hex в 16 систему
        """

        if self.is_valid_hex(cards) is False:
            return cards

        if isinstance(cards, str):
            cards = cards.split(",")

        return ",".join([str(int(s, 16)) for s in cards if s])

    def real_card(self, cards):
        """
        Создание строки из номеров card, перевод 16 числа в hex исчисление
        """

        if self.is_codos:
            return cards

        if isinstance(cards, str):
            cards = cards.split(",")
        return ",".join([hex(int(float(s)))[2:].upper() for s in cards if s])

    def get_event_time(self, card, date_from, date_to, family):
        """
        Получить все события за промежуток времени
        """
        if self.is_orion:
            data = self.exec_sql(
                file_name="get_skud_events.sql",
                replace_data={
                    "card": card,
                    "date_from": date_from,
                    "date_to": date_to,
                    "family": family,
                },
            )
            return data

        if self.is_codos:
            data = self.exec_sql(
                file_name="get_skud_events.sql",
                replace_data={
                    "card": card,
                    "date_from": date_from,
                    "date_to": date_to,
                    "family": family,
                },
            )
            return data
        if self.is_parsec:
            cards = card
            if card != " ":
                cards = self.prepare_card(card).split(",")
            data = self.exec_sql(
                file_name="get_skud_events.sql",
                replace_data={
                    "card": cards,
                    "date_from": date_from,
                    "date_to": date_to,
                    "family": family,
                },
            )
            return data
        if self.is_parsec3:
            date_from -= datetime.timedelta(seconds=self.timezone_offset)
            date_to -= datetime.timedelta(seconds=self.timezone_offset)
            data = self.exec_sql(
                file_name="get_skud_events.sql",
                replace_data={
                    "card": card,
                    "date_from": date_from,
                    "date_to": date_to,
                    "family": family,
                },
            )
            for item in data:
                item["TimeEntry"] += datetime.timedelta(seconds=self.timezone_offset)
            return data

    def list_proxy_search_result(self, Last_name, card):
        """Поиск по имени и фамилии в прокси-листе"""
        if self.is_orion:
            replace_data = {"Last_name": Last_name, "card": card}
            data = self.exec_sql(
                file_name="list_proxy_search.sql", replace_data=replace_data
            )
            return data

        if self.is_codos:
            replace_data = {"Last_name": Last_name, "card": card}
            data = self.exec_sql(
                file_name="list_proxy_search.sql", replace_data=replace_data
            )
            return data
        if self.is_parsec:
            cards = card
            if card != " ":
                cards = self.prepare_card(card).split(",")
            replace_data = {"Last_name": Last_name, "card": cards}
            data = self.exec_sql(
                file_name="list_proxy_search.sql", replace_data=replace_data
            )
            for item in data:
                if item.get("Card10"):
                    item["Card16"] = self.real_card(str(item["Card10"]))
            return data
        if self.is_parsec3:
            replace_data = {"Last_name": Last_name, "card": card}
            data = self.exec_sql(
                file_name="list_proxy_search.sql", replace_data=replace_data
            )
            return data

    def get_all_guest(self, num=None):
        if num:
            replace_data = {"num": "%{0}%".format(num)}
            data = self.exec_sql(
                file_name="get_guest_number.sql", replace_data=replace_data
            )
            return data
        else:
            data = self.exec_sql(file_name="get_all_guest.sql")
            return data

    def get_employee_by_name_from_orion(self, employee_data):
        """
        Метод для получения и сотрудников из базы данных СКУД orion по имени, фамилии и отчеству
        """
        employee_data["second_name_for_selection_by_occurrence"] = "%{0}%".format(
            employee_data.get("second_name")
        )
        return self.exec_sql(
            file_name="get_employee_by_name.sql", replace_data=employee_data
        )
