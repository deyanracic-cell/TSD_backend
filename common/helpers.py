import errno
import functools
import logging
import math
import os
import re
import smtplib
import threading
import time

from dataclasses import field
from datetime import datetime
from decimal import Decimal
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate
from functools import reduce
from json import JSONEncoder
from multiprocessing.pool import ThreadPool
from os.path import basename
from typing import Any, Iterable, Tuple, Dict, List, Union

from nevada.settings import ADMINS, DEBUG, EMAIL_FROM, EMAIL_HOST, EMAIL_PORT

logger = logging.getLogger()


def find_enum(key, find):
    """поиск енум"""
    return [x for x in find if x[1].lower() in key.lower()][0]


def get_file_name(path):
    """Возвращает имя файла из полного пути"""
    return path.rsplit("/")[-1:][0]


def mk_directory(file_path):
    """Создает древо директорий"""
    try:
        if not os.path.exists(os.path.dirname(file_path)):
            os.makedirs(file_path)
        return True
    except OSError as exc:  # Guard against race condition
        if exc.errno != errno.EEXIST:
            raise OSError(exc.errno)
        return False


def send_mail(
    subject, message, send_to, send_from=EMAIL_FROM, files=None, async_=False
):
    t = EmailThread(subject, message, send_to, send_from, files)
    t.start()
    if not async_:
        t.join()


def send_mail_to_admin(subject, message, files=None, async_=False):
    emails = [admin[1] for admin in ADMINS]
    t = EmailThread(subject, message, emails, files=files)
    t.start()
    if not async_:
        t.join()


class EmailThread(threading.Thread):
    def __init__(self, subject, message, send_to, send_from=EMAIL_FROM, files=None):
        assert isinstance(send_to, (list, tuple, set))
        self.subject = subject
        self.message = message
        self.send_to = send_to
        self.send_from = send_from
        self.files = files
        super(EmailThread, self).__init__()

    def run(self):
        try:
            msg = MIMEMultipart()
            msg["From"] = self.send_from
            msg["To"] = ",".join(self.send_to)
            msg["Date"] = formatdate(localtime=True)
            msg["Subject"] = self.subject
            msg.attach(MIMEText(self.message, "html", "utf8"))

            if self.files:
                for f in self.files:
                    with open(f, "rb") as fil:
                        part = MIMEApplication(fil.read(), Name=basename(f))
                    part["Content-Disposition"] = (
                        'attachment; filename="%s"' % basename(f)
                    )
                    msg.attach(part)
            smtp = smtplib.SMTP(EMAIL_HOST, int(EMAIL_PORT))
            # smtp.login(EMAIL_HOST_USER, EMAIL_HOST_PASSWORD)
            smtp.sendmail(self.send_from, self.send_to, msg.as_string())
            smtp.close()
        except Exception as e:
            logger.error("Send mail error: {}".format(e.args[0]))


def split_on(what, delimiter=100):
    """Разбивает список на списки по определенному количеству элементов"""
    splitted = []
    for i in range(0, len(what), delimiter):
        _delimiter = delimiter if i == 0 else delimiter + i
        splitted.append(what[i:_delimiter])
    return splitted


def translate(name):
    # Заменяем пробелы и преобразуем строку к нижнему регистру
    name = name.replace(" ", "-").lower()
    transtable = (
        # Большие буквы
        ("Щ", "Sch"),
        ("Щ", "SCH"),
        # two-symbol
        ("Ё", "Yo"),
        ("Ё", "YO"),
        ("Ж", "Zh"),
        ("Ж", "ZH"),
        ("Ц", "Ts"),
        ("Ц", "TS"),
        ("Ч", "Ch"),
        ("Ч", "CH"),
        ("Ш", "Sh"),
        ("Ш", "SH"),
        ("Ы", "Yi"),
        ("Ы", "YI"),
        ("Ю", "Yu"),
        ("Ю", "YU"),
        ("Я", "Ya"),
        ("Я", "YA"),
        # one-symbol
        ("А", "A"),
        ("Б", "B"),
        ("В", "V"),
        ("Г", "G"),
        ("Д", "D"),
        ("Е", "E"),
        ("З", "Z"),
        ("И", "I"),
        ("Й", "J"),
        ("К", "K"),
        ("Л", "L"),
        ("М", "M"),
        ("Н", "N"),
        ("О", "O"),
        ("П", "P"),
        ("Р", "R"),
        ("С", "S"),
        ("Т", "T"),
        ("У", "U"),
        ("Ф", "F"),
        ("Х", "H"),
        ("Э", "E"),
        ("Ъ", ""),
        ("Ь", ""),
        # Маленькие буквы
        # three-symbols
        ("щ", "sch"),
        # two-symbols
        ("ё", "yo"),
        ("ж", "zh"),
        ("ц", "ts"),
        ("ч", "ch"),
        ("ш", "sh"),
        ("ы", "yi"),
        ("ю", "yu"),
        ("я", "ya"),
        # one-symbol
        ("а", "a"),
        ("б", "b"),
        ("в", "v"),
        ("г", "g"),
        ("д", "d"),
        ("е", "e"),
        ("з", "z"),
        ("и", "i"),
        ("й", "j"),
        ("к", "k"),
        ("л", "l"),
        ("м", "m"),
        ("н", "n"),
        ("о", "o"),
        ("п", "p"),
        ("р", "r"),
        ("с", "s"),
        ("т", "t"),
        ("у", "u"),
        ("ф", "f"),
        ("х", "h"),
        ("э", "e"),
        ("ъ", ""),
        ("ь", ""),
    )
    # перебираем символы в таблице и заменяем
    for symb_in, symb_out in transtable:
        name = name.replace(symb_in, symb_out)
    # возвращаем переменную
    return name


class Inverter:
    """
    Класс для мультисортировки
    example:
    data = [('B', 5, 7),('A', 1, 4),('B', 5, 8)]
    reverses = (True, False, False)
    sorted(data, key=lambda x: map(Inverter, x, reverses))
    [('B', 5, 7), ('B', 5, 8), ('A', 1, 4)]
    """

    def __init__(self, item, reversed=False):
        self.item = item
        self.reversed = reversed

    def __cmp__(self, other):
        if self.reversed:
            return cmp(other.item, self.item)
        else:
            return cmp(self.item, other.item)


def cmp(a, b):
    return (a > b) - (a < b)


def timeout(max_timeout):
    """Timeout decorator, parameter in seconds."""

    def timeout_decorator(item):
        """Wrap the original function."""

        @functools.wraps(item)
        def func_wrapper(*args, **kwargs):
            """Closure for function."""
            # raises a TimeoutError if execution exceeds max_timeout
            pool = ThreadPool(processes=1)
            try:
                async_result = pool.apply_async(item, args, kwargs)
                return async_result.get(max_timeout)
            finally:
                pool.close()
                pool.join()

        return func_wrapper

    return timeout_decorator


def profiler(func):
    def wrapper(*args, **kwargs):
        if DEBUG:
            t = time.time()
            res = func(*args, **kwargs)
            exec_time = time.time() - t
            print("execution time func %s : %s " % (func.__name__, exec_time))
        else:
            res = func(*args, **kwargs)
        return res

    return wrapper


def escape(text):
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("'", "&#39;")
    )


def get_ean_checksum(barcode):
    if len(barcode) == 12:
        code = barcode[:12]
        even = reduce(lambda x, y: x + int(code[y]), [1, 3, 5, 7, 9, 11], 0)
        odd = reduce(lambda x, y: x + int(code[y]), [0, 2, 4, 6, 8, 10], 0)
        sum = even * 3 + odd
        return 10 - (sum % 10)
    return None


def get_ean_barcode(barcode, quantity):
    if len(barcode) < 7 or quantity > 99:
        return None
    code = barcode[:7]
    quantity_code = ("00000%d" % int(math.floor(quantity * 1000)))[-5:]
    checksum = str(get_ean_checksum("%s%s" % (code, quantity_code)))
    return "%s%s%s" % (code, quantity_code, checksum)


class JSONDecimalEncoder(JSONEncoder):
    """Сериализатор в json с поддержкой типа Decimal (обрабатывает как float)."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return float(obj)

        return super().default(obj)


class JSONDateTimeEncoder(JSONEncoder):
    """Сериализатор в json даты в iso формате."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class JSONUniversalEncoder(JSONEncoder):
    """Универсальный сериализатор с поддержкой базовых типов используемых в проекте."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)

        return super().default(obj)


def create_date_range_for_day(date: datetime) -> Tuple[datetime, datetime]:
    """Формирует кортеж из двух элементов с началом и окончанием переданного дня."""
    date_start = date.replace(hour=0, minute=0, second=0, microsecond=0)
    date_end = date.replace(hour=23, minute=59, second=59, microsecond=999999)
    return (date_start, date_end)


def get_first_or_none(iterable: Iterable[Any]) -> Any:
    """Извлекает первый элемент итерируемого объекта или возвращает None, если последовательность пустая.

    Args:
        iterable (iter): итерируемый объект из которого необходимо получить первый элемент.

    Returns:
        Any: первый элемент итерируемого объекта.
    """
    return next(iter(iterable), None)


def to_snake_case(name: str) -> str:
    """
    Преобразует строку из camelCase в snake_case, используя регулярные выражения.

    Args:
        name (str): Исходная строка в camelCase.

    Returns:
        str: Строка в формате snake_case.

    Пример:
        >>> to_snake_case("firstName")
        'first_name'
    """
    # Преобразование первого символа
    name = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", name)

    # Преобразование подряд идущих заглавных букв с подчеркиванием
    name = re.sub("__([A-Z])", r"_\1", name)

    # Преобразование заглавной буквы перед цифрой или другой заглавной буквой
    name = re.sub("([a-z0-9])([A-Z])", r"\1_\2", name)

    return name.lower()


def convert_keys_to_snake_case(input_dict: dict) -> dict:
    """
    Рекурсивно преобразует все ключи в словаре из camelCase в snake_case.

    Args:
        input_dict (dict): Исходный словарь.

    Returns:
        dict: Словарь с ключами в формате snake_case.
    """
    result_dict = {}
    for key, value in input_dict.items():
        new_key = to_snake_case(key)
        new_value: Union[List, Dict]
        if isinstance(value, dict):
            new_value = convert_keys_to_snake_case(value)
        elif isinstance(value, list):
            new_value = [
                convert_keys_to_snake_case(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            new_value = value

        result_dict[new_key] = new_value

    return result_dict


def blank_str_field() -> Any:
    """Обертка для определения поля которое может быть пустым, используется модулем rest_framework_dataclasses"""
    return field(
        default="",
        metadata={"serializer_kwargs": {"allow_blank": True}},
    )


def kafka_record_to_str(record: Any) -> str:
    """Строковое представление для записи полученной из Кафка."""
    return f"topic={record.topic}, partiton={record.partition}, offset: {record.offset}, key={record.key}"


def start_of_day(date: datetime) -> datetime:
    """Определяет начало дня для date."""
    return date.replace(hour=0, minute=0, second=0, microsecond=0)


def end_of_day(date: datetime) -> datetime:
    """Определяет конец дня для date."""
    return date.replace(hour=23, minute=59, second=59, microsecond=999999)
