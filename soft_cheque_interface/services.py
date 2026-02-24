from postgres.setRetail10 import SET_RETAIL_10
from service_1c.api_1c import API1CService
from .exceptions import SCIException, SCIErrors
from soft_cheques.services import SoftChequeService
from set_kit_x.services import SetKitXService


class SCIService(object):
    SET_RETAIL = SET_RETAIL_10
    SOFT_CHEQUE = SoftChequeService
    SET_KIT_X = SetKitXService

    BARCODEINFO = "/barcodeinfo/"
    USERINFO = "/user/auth/"

    @staticmethod
    def get_barcodeinfo(barcode):
        """Получение информации о товаре"""

        res = API1CService.get_auth_1c("%s%s" % (SCIService.BARCODEINFO, barcode))
        assert res, "No data %s" % SCIService.BARCODEINFO
        return res

    @staticmethod
    def get_user(barcode):
        """Получение информации о пользователе"""

        res = API1CService.get_auth_1c("%s%s" % (SCIService.USERINFO, barcode))
        assert res, "No data %s" % SCIService.USERINFO
        if not res[0].get("UserId"):
            raise SCIException(SCIErrors.absent("hms_user"))
        return res
