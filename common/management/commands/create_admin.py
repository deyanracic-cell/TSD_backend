import io
import re
import getpass
from django.core.management.base import BaseCommand
from nevada.settings import cfg_filenames, ADMINS

from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from common.helpers import translate


class Command(BaseCommand):
    help = """
            Содает супер пользователя и добавляет токен
           """

    def handle(self, *args, **options):
        admin_login = translate(ADMINS[0]).lower()

        login = (
            str(input(("Login: (Default: %s) " % admin_login).encode("866")))
            or admin_login
        )

        try:
            user = User.objects.get(username=login)
            if not user.is_superuser:
                user.is_staff = True
                user.is_superuser = True
                user.save()
            elif Token.objects.filter(user=user).exists():
                print("Пользователь уже существует!")
                exit()
        except User.DoesNotExist:
            email = (
                str(input(("Email: (Default: %s)" % ADMINS[1]).encode("866")))
                or ADMINS[1]
            )
            password = str(getpass.getpass("password: ".encode("866")))
            user = User.objects.create_superuser(
                username=login, email=email, password=password
            )
        token = Token.objects.create(user=user)
        f = io.open(cfg_filenames[0], encoding="utf8")
        cfg_data = f.read()
        f.close()

        upd_cfg_data = re.sub(
            r"AUTH_TOKEN[\s]*=[\s]*[\w\s][^\n]*",
            "AUTH_TOKEN = %s" % token.key,
            cfg_data,
        )

        f = io.open(cfg_filenames[0], "w+", encoding="utf8")
        f.write(upd_cfg_data)
        f.close()

        print(
            "Создан токен: %s\nДля пользователя %s\nИ записан в файл: %s"
            % (token.key, user.username, cfg_filenames[0])
        )
