from service_1c.api_1c import API1CService


class HMSAuthService(object):
    AUTH_URL = "user/auth/"
    MERCHANDISER_CONTROL = "merchandiser/control/"

    @staticmethod
    def get_user(barcode):
        return API1CService.get_auth_1c(url="%s%s" % (HMSAuthService.AUTH_URL, barcode))

    """    
    params: 
    • beginning – истина – начало рабочего дня, ложь - окончание;
    • code – код пользователя;
    • proxy – код прокси-карты (необязателен при окончании рабочего дня); 
    """

    @staticmethod
    def merchandiser_control(params):
        return API1CService.post_auth_1c(
            url=HMSAuthService.MERCHANDISER_CONTROL, data=params
        )
