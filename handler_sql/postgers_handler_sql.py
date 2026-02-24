import os
from .base_handler_sql import BaseHandlerSQL
import psycopg2
from psycopg2.extras import DictCursor


class PostgresHandlerSQL(BaseHandlerSQL):
    """Класс для работы с бд PostgrsSQL"""

    engine = psycopg2

    def __init__(self, config, *args, **kwargs):
        super(PostgresHandlerSQL, self).__init__(config, *args, **kwargs)
        if kwargs.get("path_sql"):
            self.path_sql = kwargs.get("path_sql")
        else:
            self.path_sql = os.path.join(self.path_sql, "postgres")

    def get_cursor(self, connection):
        return connection.cursor(cursor_factory=DictCursor)

    def get_data(self, cursor):
        return [dict(row) for row in cursor.fetchall()]
