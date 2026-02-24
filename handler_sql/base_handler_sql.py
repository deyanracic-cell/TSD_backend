import os


from decimal import Decimal
from typing import Any, Generator

import datetime

from common.helpers import timeout, profiler, escape
from .exceptions import HandlerSQLException, ErrorMessagesDB


class BaseHandlerSQL(object):
    """Базовый обработчик SQL Запросов"""

    __connection = None

    path_sql = os.path.join(os.path.dirname(__file__), "sql")
    engine: Any = None
    config = None

    def __init__(self, config, *args, **kwargs):
        self.config = config

    def __enter__(self):
        self.__connect(self.config)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def engine_connect(self, **kwargs):
        return self.engine.connect

    @timeout(15)
    def __connect(self, config):
        engine_connect = self.engine_connect()
        if isinstance(config, (list, tuple)):
            self.__connection = engine_connect(*config)
        elif isinstance(config, dict):
            self.__connection = engine_connect(**config)

        else:
            self.__connection = engine_connect(config)
        return self.__connection

    def close(self):
        self.__connection.rollback()
        self.__connection.close()

    def get_cursor(self, connection):
        return connection.cursor()

    def commit(self, connection):
        connection.commit()

    def execute(self, cursor, sql):
        cursor.execute(sql)

    def get_data(self, cursor):
        return cursor.fetchall()

    def prepare_data(self, value):
        if isinstance(value, str):
            return """'%s'""" % escape(value)
        elif isinstance(value, (datetime.datetime, datetime.date)):
            return """'%s'""" % value.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(value, (int, float)):
            return str(value)
        elif isinstance(value, Decimal):
            return str(float(value))
        elif isinstance(value, (list, tuple, Generator)):
            return ",".join([self.prepare_data(v) for v in value])
        elif value is None:
            return ""
        else:
            raise HandlerSQLException(code=ErrorMessagesDB.ERROR_TYPE_REPLACE_DATA_ITEM)

    def __get_sql(self, cursor, sql=None, file_name=None, replace_data=None):
        if sql is None and file_name:
            path = os.path.join(self.path_sql, file_name)
            if os.path.exists(path):
                with open(path) as _file:
                    sql = _file.read()
                    if replace_data:
                        if isinstance(replace_data, (dict, list, tuple)):
                            replace_data = (
                                list(replace_data.items())
                                if isinstance(replace_data, dict)
                                else replace_data
                            )
                            if replace_data:
                                for k, v in replace_data:
                                    sql = sql.replace("{%s}" % k, self.prepare_data(v))
                        else:
                            raise HandlerSQLException(
                                code=ErrorMessagesDB.ERROR_TYPE_REPLACE_DATA
                            )
            else:
                raise HandlerSQLException(message="path %s is not exist" % path)
        if sql:
            self.execute(cursor, sql)
        else:
            raise HandlerSQLException(code=ErrorMessagesDB.ERROR_MISSING_SQL_QUERY)

    @profiler
    def exec_sql(self, sql=None, file_name=None, replace_data=None):
        cursor = self.get_cursor(self.__connection)
        self.__get_sql(cursor, sql, file_name, replace_data)
        data = self.get_data(cursor)
        self.commit(self.__connection)
        return data
