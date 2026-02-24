import io
import logging
import os

import psycopg2

from psycopg2.extras import DictCursor
from typing import ClassVar, Optional

logger = logging.getLogger(__name__)


class PostgresSql(object):
    PATH_SQL_SCRIPT = os.path.join(os.path.dirname(__file__), "sql/")
    conf: ClassVar[Optional[str]] = None

    def _select(self, cursor, sql=None, file=None, replace=None):
        if sql is None and file:
            f = io.open(self.PATH_SQL_SCRIPT + file)
            sql = f.read()
            f.close()
        if replace:
            for k, v in replace.items():
                sql = sql.replace("{%s}" % k, str(v))
        cursor.execute(sql)

    def execSql(self, sql=None, file=None, replace=None, conf=None):
        r = {"errMsg": None, "data": None}
        try:
            connection_conf = self.conf
            if connection_conf is None:
                r["errMsg"] = "Ошибка подключения к БД: не задан сщт"
                return r
            connection = psycopg2.connect(connection_conf)
        except Exception:
            r["errMsg"] = "Ошибка подключения к БД"
            return r
        try:
            cursor = connection.cursor(cursor_factory=DictCursor)
        except Exception:
            r["errMsg"] = "Ошибка создания курсора"
            return r

        try:
            self._select(cursor, sql, file, replace)
            r["data"] = [dict(row) for row in cursor.fetchall()]
            connection.commit()
        except Exception as e:
            connection.rollback()
            r["errMsg"] = "Ошибка получения данных."
            logging.error(f"Ошибка получения данных из sql базы. {e}")
        if connection:
            connection.close()
        return r
