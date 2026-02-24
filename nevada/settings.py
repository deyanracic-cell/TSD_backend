import os
from datetime import date
from decimal import Decimal, getcontext, ROUND_HALF_EVEN

import sentry_sdk
from celery.schedules import crontab
from mongoengine import connect
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.celery import CeleryIntegration

import config
from nevada.conf_1c import *  # noqa: F403
from nevada.sentry import before_send  # noqa: F403, F401

# расположение папки с приложением в файловой системе сервера.
SETTINGS_PATH = os.path.dirname(os.path.dirname(__file__))

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONF_DIR = os.path.join(BASE_DIR, "conf")


# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = "y+d83d016a*&)cy9gix3w32)eqfzp)4-*ati2n7&v7)9!!l8#m"

# =============================================================================
# Настройки приложения по умолчанию
# =============================================================================
PROJECT_DEFAULT_CONFIG = {
    ("runtime", "DEBUG"): False,
    ("system", "ALLOWED_HOSTS"): "localhost",
    ("static", "MEDIA_ROOT"): os.path.join(BASE_DIR, "media"),
    ("static", "STATIC_ROOT"): os.path.join(BASE_DIR, "static"),
    ("timezone", "TIME_ZONE_Н_MOSCOW"): 7,
    ("mongo", "DATABASE_PORT"): 27017,
    ("mongo", "DATABASE_HOST"): "127.0.0.1",
}

# =============================================================================
# Инициализация настроек приложения
# =============================================================================

cfg_filenames = os.path.join(CONF_DIR, os.environ.get("HMS_CONF", "dev_eshop_new.conf"))

conf = config.ProjectConfig(filenames=cfg_filenames, defaults=PROJECT_DEFAULT_CONFIG)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = conf.get_bool("runtime", "DEBUG")
# Профилировщик запросов
PROFILER_ENABLED = conf.get_bool("runtime", "PROFILER_ENABLED")

SERVER_NAME = conf.get("system", "SERVER_NAME")

ALLOWED_HOSTS = list(conf.get("system", "ALLOWED_HOSTS"))
INTERNAL_IPS = "127.0.0.1"

# Application definition
WSGI_APPLICATION = "nevada.wsgi.application"

INSTALLED_APPS = [
    "api",
    "service_1c",
    "picking_goods",
    "common",
    "skud",
    "e_shop",
    "soft_cheques",
    "django_extensions",
]

INCLUDE_APPS = (
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "debug_toolbar",
    "rest_framework",
    "rest_framework_mongoengine",
    "rest_framework.authtoken",
    "drf_spectacular",
    "constance",
)

INSTALLED_APPS.extend(INCLUDE_APPS)

MIDDLEWARE = (
    "django.middleware.cache.UpdateCacheMiddleware",  # кеш
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "debug_toolbar.middleware.DebugToolbarMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # 'django.middleware.cache.FetchFromCacheMiddleware',  # кеш
)

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "common.utils.exception_handler.custom_exception_handler",
    "COERCE_DECIMAL_TO_STRING": False,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "HMS Mobile API",
    "DESCRIPTION": "Бэкенд мобильного приложения HMS.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/",
    "PREPROCESSING_HOOKS": [
        "common.openapi.preprocessing_filter_spec",
    ],
}

# =============================================================================
# Параметры подключения к базе данных
# =============================================================================

# Совместное использование mongoengine и djongo

# mongoengine подключение к БД для приложений перенесенных с python2.
connect(
    conf.get("mongo", "DATABASE_NAME"),
    host=conf.get("mongo", "DATABASE_HOST"),
    port=int(conf.get("mongo", "DATABASE_PORT")),
    # tz_aware=True,
)


# Дефолтная база для запросов через djongo, обслуживает системные потребности (django admin и т.п.).
DATABASES = {
    "default": {
        "ENGINE": conf.get("database", "DATABASE_ENGINE"),
        "NAME": conf.get("database", "DATABASE_NAME"),
        "CLIENT": {
            "host": conf.get("database", "DATABASE_HOST"),
            "port": conf.get_int("database", "DATABASE_PORT"),
        },
    },
    # Для soft_cheques используется механзим multi-db
    "soft_cheques": {
        "ENGINE": conf.get("soft_cheques", "ENGINE"),
        "NAME": conf.get("soft_cheques", "DATABASE"),
        "USER": conf.get("soft_cheques", "USER"),
        "PASSWORD": conf.get("soft_cheques", "PASSWORD"),
        "HOST": conf.get("soft_cheques", "SERVER"),
        "PORT": conf.get("soft_cheques", "PORT"),
    },
}

SOFT_CHEQUES_TYPE = conf.get("soft_cheques_type", "TYPE") or "set_kit_x"

SOFT_CHEQUES_PREFIX = conf.get("soft_cheques", "PREFIX")

SET_KIT_X_URL = (
    conf.get("set_kit_x", "URL") or "http://192.168.33.45:8081/set-kit/softcheques/"
)

SOFT_CHEQUE_INTERFACE_PRINTER_NAME = conf.get(
    "printer", "SOFT_CHEQUE_INTERFACE_PRINTER_NAME"
)

DATABASE_ROUTERS = ["nevada.db_routers.SoftChequesRouter"]

MIGRATION_MODULES = {"soft_cheques": None}

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

ROOT_URLCONF = "nevada.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            os.path.join(BASE_DIR, "web/templates"),
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "constance.context_processors.config",
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# =============================================================================
# Кэш
# =============================================================================
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": "redis://localhost:6379/1",
    }
}

SHOP_CODE = conf.get("main", "SHOP_CODE") or ""
SHOP_GUID = conf.get("main", "SHOP_GUID") or ""

# Константы (настройки изменяемые в runtime)
# CONSTANCE_BACKEND = 'constance.backends.database.DatabaseBackend'
# CONSTANCE_DATABASE_PREFIX = f'constance.hms.{SHOP_CODE}.'
CONSTANCE_BACKEND = "constance.backends.redisd.RedisBackend"
CONSTANCE_REDIS_CONNECTION = "redis://localhost:6379/0"
CONSTANCE_REDIS_PREFIX = f"constance.hms.{SHOP_CODE}."

# Глобальная настройка округления
# Это установит банковское округление по умолчанию для всех операций с Decimal в проекте.
PROJECT_ROUNDING = ROUND_HALF_EVEN
getcontext().rounding = PROJECT_ROUNDING

# Кастомные поля для выбора значений констант.
CONSTANCE_ADDITIONAL_FIELDS = {
    "cashbox_type_select": [
        "django.forms.fields.ChoiceField",
        {
            "widget": "django.forms.Select",
            "choices": ((None, "-----"), ("setkit", "Setkit"), ("komtet", "Komtet")),
        },
    ],
    "number": [
        "django.forms.fields.DecimalField",
        {
            "widget": "django.forms.NumberInput",
        },
    ],
    "bool": [
        "django.forms.fields.BooleanField",
        {
            "widget": "django.forms.CheckboxInput",
        },
    ],
}

CONSTANCE_CONFIG = {
    # Параметры подключения к облачным кассам KOMTET.
    "KOMTET_SHOP_ID": ("", "ID магазина", str),
    "KOMTET_SHOP_KEY": ("", "Ключ магазина", str),
    "KOMTET_QUERY_ID": ("", "Идентификатор очереди", str),
    "KOMTET_CASHBOX_ID": ("", "Идентификатор кассы", str),
    "KOMTET_CASHBOX_NAME": ("", "Имя кассы", str),
    "KOMTET_CASHBOX_SECRET_KEY": ("", "Секретный ключ кассы", str),
    "KOMTET_SUT_CASHBOX_ID": ("", "Номер кассы Комтет в базе СУТ магазина", str),
    # ESHOP
    "ESHOP_CASHBOX_DELIVERY": (
        "setkit",
        "Кассовый сервис для заказов с доставкой",
        "cashbox_type_select",
    ),
    "ESHOP_CASHBOX_SELFDELIVERY": (
        "setkit",
        "Кассовый сервис для заказов с самовывозом",
        "cashbox_type_select",
    ),
    "ESHOP_DELIVERY_BARCODE": ("", "Штрихкод услуги доставки.", str),
    "ESHOP_PACKING_BARCODE": ("", "Штрихкод услуги набора и комплектации.", str),
    "ESHOP_MAX_WEIGHT_EXCESS": (
        Decimal("0.000"),
        "Максимальное превышение кол-ва весового товара в отборке интернет-магазина.",
        "number",
    ),
    "ESHOP_MAX_COUNT_EXCESS": (
        Decimal("0"),
        "Максимальное превышение кол-ва штучного товара в отборке интернет-магазина.",
        "number",
    ),
    "ESHOP_CHEQUES_TOPIC": (
        "nevada.rn.eshop.cheques",
        "Топик для выгрузки чеков полученных из облачных касс.",
        str,
    ),
    "ESHOP_SOFT_CHEQUES_RETURN_TOPIC": (
        "nevada.rn.eshop.soft-cheques-return",
        "Топик для мягких чеков возврата",
        str,
    ),
    "ESHOP_CHEQUES_PROCESSING_TOPIC": (
        "nevada.rn.eshop.return_cheque_processing_results",
        "Топик для статусов мягких чеков возврата",
        str,
    ),
    "ESHOP_ORDERS_TOPIC": (
        "nevada.rn.eshop.orders",
        "Топик для загрузки заказов из нового ИМ.",
        str,
    ),
    "ESHOP_COMMANDS_TOPIC": (
        "nevada.rn.eshop.processing",
        "Топик для отправки команд сервису лояльности.",
        str,
    ),
    "ESHOP_MARKETPLACE_COMMANDS_TOPIC": (
        "nevada.rn.marketplace.processing",
        "Топик для отправки команд сервису лояльности.",
        str,
    ),
    "ESHOP_PARALLEL_PICKING_ENABLE": (
        False,
        "Включение параллельной отборки (в разработке! НЕ ВКЛЮЧАТЬ).",
        bool,
    ),
    "ESHOP_ORDER_RETURN_DAYS_LIMIT": (
        Decimal("4"),
        "Количество дней в течении которых можно сделать возврат.",
        "number",
    ),
    "ESHOP_MARKETPLACE_ORDERS_TOPIC": (
        "nevada.rn.marketplace.orders",
        "Топик для загрузки заказов из маркетплейсов",
        str,
    ),
    # SETMARK
    "SETMARK_ENABLE": (False, "Включить резерв марок в SetMark", bool),
    "SETMARK_URL": ("", "Адрес сервис", str),
    "SETMARK_SHOP_ID": ("", "Код магазина", str),
    "SETMARK_SHOP_INN": ("", "ИНН магазина", str),
    "SETMARK_CASHBOX_ID": ("", "Номер кассы для резерва марок", str),
    # SETRETAIL
    "SETRETAIL_ADDRESS": (conf.get("cash", "SERVER"), "Адрес Ретейла", str),
    "SETRETAIL_DB_TYPE": (conf.get("cash", "DB_TYPE"), "Тип БД", str),
    "SETRETAIL_USER": (conf.get("cash", "USER"), "Пользователь", str),
    "SETRETAIL_PASSWORD": (conf.get("cash", "PASSWORD"), "Пароль", str),
    "SETRETAIL_DATABASE": (conf.get("cash", "DATABASE"), "База данных", str),
    "SETRETAIL_SQL_BUYER_INFO": (
        conf.get("cash", "SQL_BUYER_INFO"),
        "База покупателей",
        str,
    ),
    "SETRETAIL_PORT": (conf.get("cash", "PORT"), "Порт", "number"),
    "SKUD_VERSION": (conf.get("skud", "VERSION"), "Версия", str),
    "SKUD_SERVER": (conf.get("skud", "SERVER"), "Сервер", str),
    "SKUD_USER": (conf.get("skud", "USER"), "Пользователь", str),
    "SKUD_PASSWORD": (conf.get("skud", "PASSWORD"), "Пароль", str),
    "SKUD_DATABASE": (conf.get("skud", "DATABASE"), "База данных", str),
    # Загрузка товаров
    "WARES_LOAD_ENABLE": (True, "Включить загрузку данных по товарам из Кафки.", bool),
    "WARES_LOAD_TOPIC": (
        "nevada.rn.test.mobile.wares",
        "Топик Кафка с данными товаров.",
        str,
    ),
    # Общие настройки обменов
    "KAFKA_MAX_RECORDS_PER_POLL": (
        1000,
        "Максимальное количество сообщений за один запрос к Kafka.",
        int,
    ),
    "TASK_MAX_TIME": (
        30 * 60,
        "Максимальное время выполнения задачи в секундах.",
        int,
    ),
    # Оперативные продажи
    "OPERATIONAL_SALES_ENABLE": (False, "Включить выгрузку оперативных продаж.", bool),
    "OPERATIONAL_SALES_TOPIC": (
        "nevada.rn.eshop.operational-sales",
        "Топик для выгрузки оперативных продаж.",
        str,
    ),
    # Данные для отчетов
    "REPORT_USERS_ACTIVITY_TOPIC": (
        "nevada.rn.reports.users-activity",
        "Топик для выгрузки данных активности пользователей",
        str,
    ),
    "REPORT_ORDER_RETURNS_TOPIC": (
        "nevada.rn.reports.order-returns",
        "Топик для выгрузки данных возвратов",
        str,
    ),
    # Данные для отправки ошибок
    "ORDER_LOAD_ERRORS_DESTINATION_1": (
        "",
        "Адрес для отправки уведомлений по ошибкам загрузки заказов",
        str,
    ),
    "ORDER_LOAD_ERRORS_DESTINATION_2": (
        "",
        "Адрес для отправки уведомлений по ошибкам загрузки заказов",
        str,
    ),
    "ORDER_LOAD_ERRORS_DESTINATION_3": (
        "",
        "Адрес для отправки уведомлений по ошибкам загрузки заказов",
        str,
    ),
    "ORDER_LOAD_ERRORS_DESTINATION_4": (
        "",
        "Адрес для отправки уведомлений по ошибкам загрузки заказов",
        str,
    ),
    "ORDER_LOAD_ERRORS_DESTINATION_5": (
        "",
        "Адрес для отправки уведомлений по ошибкам загрузки заказов",
        str,
    ),
}

CONSTANCE_CONFIG_FIELDSETS = {
    "КОМТЕТ": {
        "fields": (
            "KOMTET_SHOP_ID",
            "KOMTET_SHOP_KEY",
            "KOMTET_QUERY_ID",
            "KOMTET_CASHBOX_ID",
            "KOMTET_CASHBOX_NAME",
            "KOMTET_CASHBOX_SECRET_KEY",
            "KOMTET_SUT_CASHBOX_ID",
        ),
        "collapse": True,
    },
    "Интернет-магазин": {
        "fields": (
            "ESHOP_CASHBOX_DELIVERY",
            "ESHOP_CASHBOX_SELFDELIVERY",
            "ESHOP_DELIVERY_BARCODE",
            "ESHOP_PACKING_BARCODE",
            "ESHOP_MAX_WEIGHT_EXCESS",
            "ESHOP_MAX_COUNT_EXCESS",
            "ESHOP_CHEQUES_TOPIC",
            "ESHOP_ORDERS_TOPIC",
            "ESHOP_COMMANDS_TOPIC",
            "ESHOP_PARALLEL_PICKING_ENABLE",
            "ESHOP_ORDER_RETURN_DAYS_LIMIT",
            "ESHOP_SOFT_CHEQUES_RETURN_TOPIC",
            "ESHOP_CHEQUES_PROCESSING_TOPIC",
        ),
        "collapse": True,
    },
    "Маркетплейсы": {
        "fields": (
            "ESHOP_MARKETPLACE_COMMANDS_TOPIC",
            "ESHOP_MARKETPLACE_ORDERS_TOPIC",
        )
    },
    "СетМарк": {
        "fields": (
            "SETMARK_ENABLE",
            "SETMARK_URL",
            "SETMARK_SHOP_ID",
            "SETMARK_SHOP_INN",
            "SETMARK_CASHBOX_ID",
        ),
        "collapse": True,
    },
    "Кассы (Set-Retail)": {
        "fields": (
            "SETRETAIL_ADDRESS",
            "SETRETAIL_DB_TYPE",
            "SETRETAIL_USER",
            "SETRETAIL_PASSWORD",
            "SETRETAIL_DATABASE",
            "SETRETAIL_SQL_BUYER_INFO",
            "SETRETAIL_PORT",
        ),
        "collapse": True,
    },
    "База SKUD": {
        "fields": (
            "SKUD_VERSION",
            "SKUD_SERVER",
            "SKUD_USER",
            "SKUD_PASSWORD",
            "SKUD_DATABASE",
        ),
        "collapse": True,
    },
    "Загрузка товаров": {
        "fields": (
            "WARES_LOAD_ENABLE",
            "WARES_LOAD_TOPIC",
        ),
        "collapse": True,
    },
    "Общие настройки обменов": {
        "fields": (
            "KAFKA_MAX_RECORDS_PER_POLL",
            "TASK_MAX_TIME",
        ),
        "collapse": True,
    },
    "Оперативные продажи": {
        "fields": (
            "OPERATIONAL_SALES_ENABLE",
            "OPERATIONAL_SALES_TOPIC",
        ),
        "collapse": True,
    },
    "Отчеты": {
        "fields": ("REPORT_USERS_ACTIVITY_TOPIC", "REPORT_ORDER_RETURNS_TOPIC"),
        "collapse": True,
    },
    "Ошибки": {
        "fields": (
            "ORDER_LOAD_ERRORS_DESTINATION_1",
            "ORDER_LOAD_ERRORS_DESTINATION_2",
            "ORDER_LOAD_ERRORS_DESTINATION_3",
            "ORDER_LOAD_ERRORS_DESTINATION_4",
            "ORDER_LOAD_ERRORS_DESTINATION_5",
        ),
        "collapse": True,
    },
}


# Internationalization
LANGUAGE_CODE = "ru"
TIME_ZONE = conf.get("timezone", "TIME_ZONE")
TIME_ZONE_H_MOSCOW = conf.get_int("timezone", "TIME_ZONE_H_MOSCOW")
USE_I18N = False
USE_L10N = False
USE_TZ = False

# REDIS related settings
REDIS_HOST = "localhost"
REDIS_PORT = "6379"
REDIS_BACKEND = f"redis://{REDIS_HOST}:{REDIS_PORT}"

# Celery settings
CELERY_REDIS_DB = conf.get("celery", "REDIS_DB") or "0"
CELERY_BROKER_URL = REDIS_BACKEND + f"/{CELERY_REDIS_DB}"
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 3600}
CELERY_ACCEPT_CONTENT = ["application/json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = False

# Расписание периодических задач
CELERY_BEAT_SCHEDULE = {
    "load_wares_from_1c": {
        "task": "e_shop.tasks.load_wares_from_1c",
        "schedule": crontab(minute="*/5"),
    },
}

# TODO: костыль для  выборочного запуска заданий ИМ на определенных магазинах, нужно вынести настройку таких заданий в админку.
INTERNET_SHOP_CODES = (
    "01",
    "04",
    "09",
)  # магазины которые выполняют отборку заказов для интернет-магазина
YANDEX_SHOP_CODE = {
    "01",
    "72",
    "76",
    "85",
    "86",
    "87",
    "96",
}  # магазины которые выполняют отборку заказов для яндекса

if SHOP_CODE.lower() in INTERNET_SHOP_CODES:
    CELERY_BEAT_SCHEDULE.update(
        {
            "load_loyality_orders": {
                "task": "e_shop.tasks.load_loyality_orders",
                "schedule": crontab(minute="*/3"),
            },
            "load_soft_return_cheque_status_from_kafka": {
                "task": "e_shop.tasks.load_soft_return_cheque_status_from_kafka",
                "schedule": crontab(minute="*/5"),
            },
            "load_cheque_return_to_komtet": {
                "task": "e_shop.tasks.load_cheque_return_to_komtet",
                "schedule": crontab(minute="*/5"),
            },
            "load_komtet_cheques": {
                "task": "e_shop.tasks.load_komtet_cheques",
                "schedule": crontab(minute="*/5"),
            },
            "send_komtet_cheques_to_kafka": {
                "task": "e_shop.tasks.send_komtet_cheques_to_kafka_for_prev_day",
                "schedule": crontab(hour=[0], minute=[30]),
            },
            "export_operational_sales": {
                "task": "e_shop.tasks.export_operational_sales",
                "schedule": crontab(minute="*/5"),
            },
            "send_users_activity_to_kafka_for_prev_day": {
                "task": "e_shop.tasks.send_users_activity_to_kafka_for_prev_day",
                "schedule": crontab(hour=[0], minute=[30]),
            },
            "send_order_returns_to_kafka_for_prev_day": {
                "task": "e_shop.tasks.send_order_returns_to_kafka_for_prev_day",
                "schedule": crontab(hour=[0], minute=[30]),
            },
        }
    )
if SHOP_CODE.lower() in YANDEX_SHOP_CODE:
    CELERY_BEAT_SCHEDULE.update(
        {
            "load_marketplace_orders": {
                "task": "e_shop.tasks.load_marketplace_orders",
                "schedule": crontab(minute="*/3"),
            },
        }
    )
if SHOP_CODE.lower() in YANDEX_SHOP_CODE or SHOP_CODE.lower() in INTERNET_SHOP_CODES:
    CELERY_BEAT_SCHEDULE.update(
        {
            "retry_failed_loyality_order_loads": {
                "task": "e_shop.tasks.retry_failed_loyality_order_loads",
                "schedule": crontab(minute=[50]),
            },
            "retry_failed_wares_loads": {
                "task": "e_shop.tasks.retry_failed_wares_loads",
                "schedule": crontab(minute=[50]),
            },
        }
    )
# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/1.8/howto/static-files/

MEDIA_URL = "/media/"
MEDIA_ROOT = conf.get("static", "MEDIA_ROOT")
STATIC_URL = "/static/"
STATIC_ROOT = conf.get("static", "STATIC_ROOT")

STATICFILES_DIRS = [os.path.join(BASE_DIR, "assets")]

# Межсайтовые запросы

CORS_URLS_REGEX = r"^/api/.*$"

CORS_ORIGIN_ALLOW_ALL = True

CORS_ALLOW_METHODS = (
    "DELETE",
    "GET",
    "OPTIONS",
    "PATCH",
    "POST",
    "PUT",
)

PRINT_TMP_DIR = None
PRINT_PRINTER_NAME = None

ADMINS = (
    ("Павел", "tsimbal.p@samberi.com"),
    ("Николай", "kolpak.n@samberi.com"),
)

SKUD_SUPPORT = (
    "kluchko.a@samberi.com",
    "sachuk_m@samberi.com",
)

EMAIL_FROM = conf.get("email", "EMAIL_FROM")


# EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = conf.get("email", "EMAIL_HOST")
EMAIL_HOST_USER = conf.get("email", "EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = conf.get("email", "EMAIL_HOST_PASSWORD")
EMAIL_PORT = conf.get_int("email", "EMAIL_PORT")
SERVER_EMAIL = conf.get("email", "SERVER_EMAIL")
EMAIL_USE_SSL = True
EMAIL_USE_TLS = False

# Указывает таймаут в секундах для блокирующих операций, таких как попытка подключения
EMAIL_TIMEOUT = 10

# Информация о сайте
LOCAL_DOMAIN = conf.get("site", "LOCAL_DOMAIN")

DEFAULT_CHARSET = "UTF-8"

# 1с Configs
C1_ROOT_URL = conf.get("service1c", "URL_SERVICE_1C")

C1_HTTP_HEADERS = {
    "Content-Type": "application/json",
    "charset": "utf-8",
}

LOGIN_PASSWORD_1C = conf.get("service1c", "AUTHORIZATION")

# SKUD
SKUD = {
    "VERSION": conf.get("skud", "VERSION"),
    "SERVER": conf.get("skud", "SERVER"),
    "USER": conf.get("skud", "USER"),
    "PASSWORD": conf.get("skud", "PASSWORD"),
    "DATABASE": conf.get("skud", "DATABASE"),
}

# E-Shop
ORDERS_URL = conf.get("e-shop", "ORDERS_URL")

ESHOP = {
    "CASHBOX_DEFAULT": conf.get("eshop", "CASHBOX_DEFAULT"),
    "CASHBOX_DELIVERY": conf.get("eshop", "CASHBOX_DELIVERY"),
    "ORDER_TRANSFER_DAYS_LIMIT": conf.get_int("eshop", "ORDER_TRANSFER_DAYS_LIMIT"),
}

# KAFKA
KAFKA_BOOTSTRAP_SERVERS = conf.get("kafka", "BOOTSTRAP_SERVERS").split(",")
KAFKA_SASL_PLAIN_USERNAME = conf.get("kafka", "SASL_PLAIN_USERNAME")
KAFKA_SASL_PLAIN_PASSWORD = conf.get("kafka", "SASL_PLAIN_PASSWORD")
KAFKA_SASL_MECHANISM = conf.get("kafka", "SASL_MECHANISM")
KAFKA_SECURITY_PROTOCOL = conf.get("kafka", "SECURITY_PROTOCOL")
KAFKA_RETRIES = conf.get_int("kafka", "RETRIES")
KAFKA_CONSUMER_GROUP_ID = (
    conf.get("kafka", "CONSUMER_GROUP_ID") or f"hms-mobile-{SHOP_CODE}"
)
KAFKA_CHEQUE_TOPIC = conf.get("kafka", "CHEQUE_TOPIC")
KAFKA_PICKED_ORDER_TOPIC = (
    conf.get("kafka", "PICKED_ORDER_TOPIC") or "nevada.rn.eshop.pickedorders"
)
KAFKA_MARKETPLACE_PICKED_ORDER_TOPIC = (
    conf.get("kafka", "MARKETPLACE_PICKED_ORDER_TOPIC")
    or "nevada.rn.marketplace.pickedorders"
)
ESHOP_SOFT_CHEQUES_RETURN_TOPIC = (
    conf.get("kafka", "ESHOP_SOFT_CHEQUES_RETURN_TOPIC")
    or "nevada.rn.eshop.soft-cheques-return"
)
ESHOP_CHEQUES_PROCESSING_TOPIC = (
    conf.get("kafka", "ESHOP_CHEQUES_PROCESSING_TOPIC")
    or "nevada.rn.eshop.return_cheque_processing_results"
)

KAFKA_API_VERSION = conf.get("kafka", "API_VERSION")
if KAFKA_API_VERSION:
    KAFKA_API_VERSION = tuple(map(int, KAFKA_API_VERSION.split(".")))

# LOGGING
NGINX_ACCESS_LOG = conf.get("logs", "NGINX_ACCESS_LOG")
NGINX_ERROR_LOG = conf.get("logs", "NGINX_ERROR_LOG")
MAIN_LOG = conf.get("logs", "MAIN_LOG")

main_root, main_ext = os.path.splitext(MAIN_LOG)
WARES_LOADER_TASK_LOG = f"{main_root}-ware-import{main_ext}"


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"require_debug_false": {"()": "django.utils.log.RequireDebugFalse"}},
    "formatters": {
        "verbose": {
            "format": "%(asctime)s | %(processName)-12s | %(name)-25s | "
            "%(levelname)-8s | %(message)s"
        },
    },
    "handlers": {
        # "mail_admins": {"level": "ERROR", "filters": ["require_debug_false"], "class": "django.utils.log.AdminEmailHandler"},
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
        "file": {
            "level": "DEBUG",
            "class": "logging.handlers.RotatingFileHandler",
            "filename": MAIN_LOG,
            "formatter": "verbose",
            "maxBytes": 5 * 1024 * 1024,  # макс. размер лога 5Мб
            "backupCount": 10,
        },
        "wares_loader": {
            "level": "INFO",
            "class": "logging.handlers.RotatingFileHandler",
            "filename": WARES_LOADER_TASK_LOG,
            "formatter": "verbose",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 10,
        },
    },
    "loggers": {
        "": {"handlers": ["file", "console"], "level": "DEBUG", "propagate": False},
        "wares_loader": {
            "handlers": ["wares_loader"],
            "level": "INFO",
            "propagate": False,
        },
        "kafka": {"level": "WARNING"},
        "kafka.conn": {"level": "ERROR"},
        "kafka.coordinator": {"level": "WARNING"},
        "kafka.coordinator.heartbeat": {"level": "WARNING"},
        "kafka.consumer": {"level": "WARNING"},
        "celery.beat": {"level": "WARNING"},
        "celery.worker.strategy": {"level": "WARNING"},
        "celery.worker.consumer": {"level": "WARNING"},
        # "celery.app.trace": {"level": "WARNING"},
    },
}

# Конфигурация правил по датам (можно вынести в отдельный файл)
VAT_RULES = [
    {
        "forbidden": "22",
        "before": date(2026, 1, 1),
        "message": "VAT 22% is not allowed before 2026-01-01.",
    },
    {
        "forbidden": "20",
        "after_or_equal": date(2026, 1, 1),
        "message": "VAT 20% is not allowed on or after 2026-01-01.",
    },
]

# SENTRY
if os.environ.get("HMS_CONF"):
    SENTRY_DSN: str = (
        conf.get("sentry", "DSN")
        or "https://d5cc3634a8ba8deb98119d237f164434@sentry.samberi.com/10"
    )
    if SENTRY_DSN:
        sentry_sdk.init(
            dsn=SENTRY_DSN,
            integrations=[DjangoIntegration(), CeleryIntegration()],
            # Set traces_sample_rate to 1.0 to capture 100%
            # of transactions for performance monitoring.
            # We recommend adjusting this value in production.
            traces_sample_rate=1.0,
            # If you wish to associate users to errors (assuming you are using
            # django.contrib.auth) you may enable sending PII data.
            send_default_pii=True,
            before_send=before_send,
        )
