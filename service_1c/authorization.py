from rest_framework.authentication import BasicAuthentication
from rest_framework.exceptions import AuthenticationFailed
from django.contrib.auth.models import User
from service_1c.models import RequestAuth


class TokenUserAuthentication(BasicAuthentication):
    def authenticate(self, request):
        # if request.META.get('HTTP_COOKIE')
        if request.META.get("HTTP_AUTH") == "tokAuth":
            if request.session.get("auth") is True:
                user = User()
                if user.is_authenticated.value is not True:
                    setattr(user, "is_authenticated", lambda: True)
                return user, None

            elif request.META.get("HTTP_COOKIE"):
                cookie = request.META.get("HTTP_COOKIE").split(";")
                token = ""
                for cook in cookie:
                    if "token" not in cook:
                        pass
                    else:
                        if cook[0] == "t":
                            token = cook.replace("token=", "")
                        else:
                            token = cook.replace(" token=", "")
                try:
                    user = RequestAuth.objects.get(token=token)
                    request.session["auth"] = True
                    # if (user.is_authenticated.value is not True):
                    setattr(user, "is_authenticated", lambda: True)
                    return user, None

                except User.DoesNotExist:
                    raise AuthenticationFailed("Invalid token")
            else:
                return None
        elif request.META.get("HTTP_AUTH") == "none":
            user = User()
            if user.is_authenticated.value is not True:
                setattr(user, "is_authenticated", lambda: True)
            return user, None
        else:
            return None
