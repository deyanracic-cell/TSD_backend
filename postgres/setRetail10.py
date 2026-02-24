import datetime

import pytz
from constance import config
from postgres.select import PostgresSql
from nevada.settings import TIME_ZONE

"Конфигурации подключения к серверу"
confObj = (
    ("dbname", config.SETRETAIL_DATABASE),
    ("user", config.SETRETAIL_USER),
    ("password", config.SETRETAIL_PASSWORD),
    ("host", config.SETRETAIL_ADDRESS),
    ("port", config.SETRETAIL_PORT),
)


class SetRetail10(PostgresSql):
    """Конфигурации подключения собираются в строку подключенияя"""

    conf = " ".join(["""{0}={1}""".format(key, value) for key, value in confObj])

    def barcode_info(self, barcode):
        """Получение информации по товару из базы CASH СУБД Postgres"""
        tz_offset = (
            pytz.timezone(TIME_ZONE).utcoffset(datetime.datetime.now()).seconds
            // 60
            // 60
        )
        fill_zero_barcode = barcode.zfill(7)
        data = self.execSql(
            file="barcode_info.sql",
            replace={
                "barcode": barcode,
                "tz_offset": tz_offset,
                "fill_zero_barcode": fill_zero_barcode,
            },
            conf=self.conf,
        )
        data["postgres"] = True
        return data

    def today(self):
        data = self.execSql(file="sales_today.sql")
        return data

    def shop_report_today(self):
        data = self.execSql(file="cash_shop-report-today.sql")
        return data

    def get_cash_summary_today(self):
        data = self.execSql(file="cash_summary_today.sql")
        return data

    def get_current_data_cashier(self, warecode):
        data = self.execSql(
            file="current_data_cashier.sql", replace=dict(warecode=warecode)
        )
        return data

    def wares_info(self, wares):
        """Получение информации по списку товаров из базы SetRetail."""
        # TODO: требуется перевод на один запрос для всего списка вместо цикла.
        result = {}
        for ware in wares:
            info = self.barcode_info(ware)
            result[ware] = info["data"][0] if info["data"] else None

        return result


SET_RETAIL_10 = SetRetail10()
