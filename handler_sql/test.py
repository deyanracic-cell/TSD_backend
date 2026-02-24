from django.test import TestCase
from .mssql_handler_sql import MSSQLHandlerSQL
from .postgers_handler_sql import PostgresHandlerSQL
from nevada.settings import conf
from multiprocessing import TimeoutError
# from multiprocessing.dummy import Pool as ThreadPool

from common.helpers import timeout

# Create your tests here.

DATABASES_LIST = (
    ("skud", MSSQLHandlerSQL),
    ("cash", PostgresHandlerSQL),
    # ('summary', MSSQLHandlerSQL),
    # ('soft_cheques', PostgresHandlerSQL),
)


def connect(args):
    handler, config, name_conf = args
    try:

        @timeout(5)
        def conn():
            with handler(config):
                print("%s complete!" % name_conf)
                return dict(
                    config=name_conf,
                    database=config["database"],
                    connection="Complete!",
                    error=False,
                )

        return conn()
    except TimeoutError:
        return dict(
            config=name_conf,
            database=config["database"],
            connection="Fail!",
            message="Timeout error!",
            error=True,
        )
    except Exception as e:
        message = e.message
        if isinstance(message, (list, tuple)):
            message = " ".join([str(it) for it in message])

        print("Error: %s" % name_conf)
        print(e)

        return dict(
            config=name_conf,
            database=config["database"],
            connection="Fail!",
            message=message,
            error=True,
        )


def test_connection():
    configs = []
    for name_conf, handler in DATABASES_LIST:
        config = dict(
            host=conf.get(name_conf, "SERVER"),
            user=conf.get(name_conf, "USER"),
            password=conf.get(name_conf, "PASSWORD"),
            database=conf.get(name_conf, "DATABASE"),
        )
        port = conf.get(name_conf, "PORT")
        if port:
            config.update(port=port)
        configs.append((handler, config, name_conf))

    results = list(map(connect, configs))
    return results


class TestConnectDatabases(TestCase):
    def testBasic(self):
        results = test_connection()
        for item in results:
            self.assertEqual(
                item.get("error"), False, msg="Fail: %s!" % item.get("config")
            )
