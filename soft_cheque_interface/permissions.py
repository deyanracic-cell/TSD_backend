from rest_framework.permissions import BasePermission
from .models import User, Interface
from mongoengine.errors import DoesNotExist


class UserPermission(BasePermission):
    def has_permission(self, request, view):
        user_id = request.data.get("user_id") or request.GET.get("user_id")
        if not user_id:
            return False
        try:
            user = User.objects.get(user_id=user_id)
            request.user = user
        except DoesNotExist:
            return False
        return True


class UserInterfacePermission(UserPermission):
    def has_permission(self, request, view):
        if not super(UserInterfacePermission, self).has_permission(request, view):
            return False
        interface_id = request.data.get("interface")
        if not interface_id:
            return False
        try:
            interface = Interface.objects.get(pk=interface_id)
        except DoesNotExist:
            return False
        request.interface = interface
        return len([x for x in interface.users if x == request.user])
