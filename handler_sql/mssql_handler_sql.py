import os
from .base_handler_sql import BaseHandlerSQL
import pymssql


class MSSQLHandlerSQL(BaseHandlerSQL):
    """Класс для работы с бд MSSQL"""

    engine = pymssql

    def __init__(self, config, *args, **kwargs):
        super(MSSQLHandlerSQL, self).__init__(config, *args, **kwargs)
        if kwargs.get("path_sql"):
            self.path_sql = kwargs.get("path_sql")
        else:
            self.path_sql = os.path.join(self.path_sql, "mssql")

    def get_cursor(self, connection):
        return connection.cursor(as_dict=True)
