from postgres.select import PostgresSql
from nevada.settings import conf

# Конфигурации подключения к серверу

CONF_OBJ = (
    ("dbname", conf.get("soft_cheques", "DATABASE")),
    ("user", conf.get("soft_cheques", "USER")),
    ("password", conf.get("soft_cheques", "PASSWORD")),
    ("host", conf.get("soft_cheques", "SERVER")),
    ("port", conf.get("soft_cheques", "PORT")),
)


class SoftCheques(PostgresSql):
    """
    Конфигурации подключения собираются в строку подключения.
    """

    conf = " ".join(["""{0}={1}""".format(key, value) for key, value in CONF_OBJ])

    def create_check(self, params):
        """
        Method create check in soft_cheques database.
        """
        sql = """ INSERT INTO public.cheques_tab (
                    status,
                    create_date,
                    user_id)
                    VALUES ({status}, timestamp \'{create_date}\', {user_id}) returning id; """
        replace = {
            # 'barcode': params['barcode'],
            "status": int(params["status"]),
            "create_date": params["create_date"],
            "user_id": int(params["user_id"]),
        }
        return self.execSql(sql=sql, replace=replace)

    def get_check_info(self, params):
        """
        Method get list of wares from check.
        """
        sql = """ SELECT id, cheque_id, product_code, product_name, barcode, quantity, price
                  FROM public.goods_tab
                  WHERE cheque_id={check_id}; """
        replace = {"check_id": params["check_id"]}
        return self.execSql(sql=sql, replace=replace)

    def complete(self, params):
        """
        Method set status 1 to complete check.
        """
        sql = """ UPDATE public.cheques_tab
                  SET status={status}
                  WHERE barcode={barcode}; """
        replace = {"status": params["status"], "barcode": params["barcode"]}

        return self.execSql(sql=sql, replace=replace)

    def change_check(self, parameter_list):
        """
        Method update list of goods in check.
        """
        sql = """ UPDATE public.goods_tab
                  SET quantity=25
                  WHERE cheque_id=4 AND product_code='123456'; """
        replace = {
            "quantity": parameter_list["quantity"],
            "cheque_id": parameter_list["cheque_id"],
            "product_code": parameter_list["product_code"],
        }

        return self.execSql(sql=sql, replace=replace)

    def get_check(self, parameter_list):
        """
        Mehtod return the last open check for current user.
        """
        sql = """ SELECT id, barcode, status, create_date
                  FROM public.cheques_tab
                  WHERE barcode={login}; """
        replace = {"login": parameter_list["login"]}

        return self.execSql(sql=sql, replace=replace)

    def remove_wares(self, parameter_list):
        """
        Method remove wares from wares list in DB.
        """
        sql = """ 
                DELETE FROM public.goods_tab
	            WHERE cheque_id={cheque_id} 
	            AND product_code={product_code}; """
        replace = {
            "cheque_id": parameter_list["cheque_id"],
            "product_code": parameter_list["product_code"],
        }

        return self.execSql(sql=sql, replace=replace)

    def get_check_list(self, parameter_list):
        """
        Method get list of checks from DB with status 0.
        """

        sql = """ 
                SELECT id, barcode, create_date 
                FROM public.cheques_tab 
                WHERE user_id={user_id} 
                AND status={status}; 
              """
        replace = {"user_id": parameter_list["user_id"], "status": "0"}

        return self.execSql(sql=sql, replace=replace)

    def send_wares_to_check(self, parameter_list):
        """
        Method send wares to DB.
        """

        sql = """   DO $$
                    DECLARE	check_id integer; 
                    BEGIN
                        INSERT INTO public.cheques_tab (status, create_date, user_id)
                        VALUES (0, current_timestamp, {user_id})
                        returning id
                        into check_id;

                        INSERT INTO public.goods_tab (cheque_id, product_code, product_name, barcode, quantity, price) 
                        VALUES  """.replace("{user_id}", parameter_list["user_id"])
        colon = ""

        for row in parameter_list["wares_list"]:
            sql += colon
            sql += (
                " (check_id, '"
                + str(row["code"])
                + "', '"
                + row["name"]
                + "', '"
                + row["barcode"]
                + "', "
                + str(row["amount"])
                + ", "
                + str(row["price"])
                + ")"
            )
            colon = ", "

        sql += "; "

        sql += """  CREATE TEMP TABLE tmp_table_cheques_tab_id ON COMMIT DROP 
                        AS
                        select t.id as check_id, t.barcode as barcode
                        from public.cheques_tab t
                        where t.id = check_id;
                    END $$;

                    select *
                    from tmp_table_cheques_tab_id; """

        # sql = """   DO $$
        #             DECLARE	check_id integer;
        #             BEGIN
        #                 INSERT INTO public.cheques_tab (status, create_date, user_id)
        #                 VALUES (0, current_timestamp, {user_id})
        #                 returning id
        #                 into check_id;

        #                 INSERT INTO public.goods_tab (cheque_id, product_code, product_name, barcode, quantity, price)
        #                 VALUES (check_id, 12345, 'Test', 'BARCODE', 1, 1.234);

        #                 CREATE TEMP TABLE tmp_table_cheques_tab_id ON COMMIT DROP
        #                 AS
        #                 select t.id as check_id, t.barcode as barcode
        #                 from public.cheques_tab t
        #                 where t.id = check_id;
        #             END $$;

        #             select *
        #             from tmp_table_cheques_tab_id;
        # """

        return self.execSql(sql=sql)
