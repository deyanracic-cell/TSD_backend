import io
import re
import getpass
from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token
from nevada.settings import cfg_filenames
from django.contrib.auth import authenticate


class Command(BaseCommand):
    help = """
            Обновляет токен
           """

    def handle(self, *args, **options):
        login = str(eval(input("Login: ".encode("866"))))
        password = str(getpass.getpass("password: ".encode("866")))
        user = authenticate(username=login, password=password)

        if user:
            token, create = Token.objects.get_or_create(user=user)
            if not create:
                token.delete()
                token = Token.objects.create(user=user)

            if user.is_superuser:
                f = io.open(cfg_filenames[0], encoding="utf8")
                cfg_data = f.read()
                f.close()

                upd_cfg_data = re.sub(
                    r"AUTH_TOKEN[\s]*?=[\s]*?[^\n]*?",
                    "AUTH_TOKEN = %s" % token.key,
                    cfg_data,
                )

                f = io.open(cfg_filenames[0], "w+", encoding="utf8")
                f.write(upd_cfg_data)
                f.close()
                print(
                    "Токен обновлен: %s\nДля пользователя %s\nИ записан в файл: %s"
                    % (user.auth_token.key, user.username, cfg_filenames[0])
                )
            else:
                print(
                    "Токен обновлен: %s\nДля пользователя %s"
                    % (token.key, user.username)
                )

        else:
            print("Нет такого пользователя!")
