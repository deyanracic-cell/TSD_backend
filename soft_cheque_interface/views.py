import functools
from mongoengine.errors import DoesNotExist

from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.decorators import action

from .exceptions import SCIException, SCIErrors
from .models import Ware, Interface, Unit, User, SoftCheque, SoftChequeWare
from .serializers import (
    WareSerializer,
    InterfaceSerializer,
    UnitSerializer,
    UserSerializer,
    InterfaceWareSerializer,
    SoftChequeSerializer,
)
from .permissions import UserPermission, UserInterfacePermission
from common.decorators import handle_error

# Create your views here.


def handle_interface(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        interface_id = request.data.get("interface")
        assert interface_id, SCIErrors.no_data("код интерфейса")
        try:
            interface = Interface.objects.get(pk=interface_id)
        except DoesNotExist:
            raise SCIException(SCIErrors.absent("интерфейс"))
        request.interface = interface
        return method(self, request, *args, **kwargs)

    return wrapper


class SCIPublicView(viewsets.ViewSet):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @handle_error()
    @action(detail=True)
    def create_user(self, request):
        barcode = request.data.get("barcode")
        assert barcode, SCIErrors.no_data("barcode")
        user = User.objects.get_by_barcode(barcode)
        return UserSerializer(user).data

    @handle_error()
    @action(detail=True)
    def get_wares(self, request):
        return [WareSerializer(ware).data for ware in Ware.objects.all()]

    @handle_error()
    @action(detail=True)
    def get_units(self, request):
        return [UnitSerializer(unit).data for unit in Unit.objects.all()]

    @handle_error()
    @action(detail=True)
    def add_unit(self, request):
        name = request.data.get("name")
        ratio = request.data.get("ratio")
        main = request.data.get("main")
        assert name and ratio, SCIErrors.no_data("ед изменрения или соотношение")
        unit = Unit.objects.get_or_create(name=name, ratio=ratio, main=main)
        return UnitSerializer(unit).data

    @handle_error()
    @action(detail=True)
    def remove_unit(self, request):
        unit_id = request.data.get("unit")
        assert unit_id, SCIErrors.no_data("ед измерения")
        try:
            unit = Unit.objects.get(pk=unit_id)
        except DoesNotExist:
            raise SCIException(SCIErrors.absent("ед измерения"))
        unit.delete()
        return True

    @handle_error()
    @action(detail=True)
    def get_interfaces(self, request):
        barcode = request.GET.get("barcode")
        assert barcode, SCIErrors.no_data("пользователь")
        user = User.objects.get_by_barcode(barcode)
        return [
            InterfaceSerializer(interface).data
            for interface in Interface.objects(users=user)
        ]


class SCIUserView(viewsets.ViewSet):
    """Создание интерфейса"""

    authentication_classes = ()
    permission_classes = (UserPermission,)

    @handle_error()
    @action(detail=True)
    def create_interface(self, request):
        name = request.data.get("name")
        assert name, SCIErrors.no_data("Имя")
        if Interface.objects(name=name).count():
            raise SCIException(SCIErrors.already_exists("Интерфейс с таким именем"))
        interface = Interface(name=name, users=[request.user])
        interface.save()
        return InterfaceSerializer(interface).data


class SCIInterfaceView(viewsets.ViewSet):
    """Администрирование интерфейсов"""

    authentication_classes = ()
    permission_classes = (UserInterfacePermission,)

    @handle_error()
    @handle_interface
    @action(detail=True)
    def get_interface(self, request):
        request.interface.update_prices()
        return InterfaceSerializer(request.interface).data

    @handle_error()
    @handle_interface
    @action(detail=True)
    def add_interface_user(self, request):
        barcode = request.data.get("barcode")
        assert barcode, SCIErrors.no_data("barcode")
        user = request.interface.add_user(barcode)
        return UserSerializer(user).data

    @handle_error()
    @handle_interface
    @action(detail=True)
    def remove_interface_user(self, request):
        barcode = request.data.get("barcode")
        assert barcode, SCIErrors.no_data("barcode")
        assert not barcode == request.user.barcode, SCIErrors.delete_error("себя")
        request.interface.remove_user(barcode)
        return True

    @handle_error()
    @handle_interface
    @action(detail=True)
    def remove_interface(self, request):
        request.interface.delete()
        return True

    @handle_error()
    @handle_interface
    @action(detail=True)
    def add_ware(self, request):
        code = request.data.get("code")
        assert code, SCIErrors.no_data("код товара")
        interface_ware = request.interface.add_ware(code)
        return InterfaceWareSerializer(interface_ware).data

    @handle_error()
    @handle_interface
    @action(detail=True)
    def remove_ware(self, request):
        code = request.data.get("code")
        assert code, SCIErrors.no_data("код товара")
        request.interface.remove_ware(code)
        return True

    @handle_error()
    @handle_interface
    @action(detail=True)
    def change_ware_unit(self, request):
        code = request.data.get("code")
        unit_id = request.data.get("unit")
        # unit_name = request.data.get('unit_name')
        unit_ratio = request.data.get("unit_ratio")
        assert code and (unit_id or unit_ratio), SCIErrors.no_data(
            "код товара | ед измерения"
        )
        unit = request.interface.change_ware_unit(code, unit_ratio, unit_id)
        return UnitSerializer(unit).data

    @handle_error()
    @handle_interface
    @action(detail=True)
    def create_cheque(self, request):
        wares = request.data.get("wares")
        assert wares, SCIErrors.no_data("товары")
        try:
            iter(wares)
        except TypeError:
            raise SCIException(SCIErrors.wrong_format)
        cheque_wares = []
        for ware in wares:
            try:
                w = Ware.objects(code=ware["ware"]["ware"]["code"])[0]
            except IndexError:
                raise SCIException(SCIErrors.absent("товар"))
            iwares = [x for x in request.interface.wares if x.ware == w]
            if len(iwares):
                cheque_wares.append(
                    SoftChequeWare(
                        ware=w,
                        quantity=ware["quantity"] * iwares[0].unit.ratio,
                    )
                )
        soft_cheque = SoftCheque(wares=cheque_wares, interface=request.interface)
        soft_cheque.create_soft_cheque(request.user)
        try:
            soft_cheque.print_cheque()
        except Exception:
            raise SCIException(SCIErrors.print_cheque)
        return SoftChequeSerializer(soft_cheque).data
