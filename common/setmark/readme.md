# Модуль интеграции с сервисом СетМарк
Модуль разработан в рамках задачи: https://easyredmine.samberi.com/issues/10376
Управляет резервом марок честного знака в сервисе *СетМарк*, для защиты от повторной продажи марки в рамках сети.

## Настройки
Для работы модуля необходимо настроить раздел `setmark` в конфиг файле приложения:
```ini
[setmark]
# Адрес АПИ сервиса СетМарк.
URL = http://10.100.104.4:9000

# Код магазина для кассового ПО
SHOP_ID = 1

# ИНН vfufpbyf
SHOP_INN = 2723205733

# Номер кассы для резервирования марок, аналогичен komtet.SUT_CASHBOX_ID
CASHBOX_ID = 10001
```
Эти настройки будут подгружаться при инициализации объекта соединения с *СетМарк*.

## Пример работы с модулем
```python
from nevada.settings import SETMARK_URL, SETMARK_SHOP_ID, SETMARK_SHOP_INN, SETMARK_CASHBOX_ID
from common.setmark.setmark import SetmarkService, ProductType, ProductTypeHMS, MarkData
from common.setmark.exceptions import SetmarkException

order_num = '94315'
mark_data = MarkData(r'0104640013510187215laGZp-MpfSA)93aIc3', ProductType.MILK)
mark_data2 = MarkData(f'0104607100711759215H,8I693dGVz', ProductType.MILK)

setmark = SetmarkService(SETMARK_URL, SETMARK_SHOP_ID, SETMARK_SHOP_INN, SETMARK_CASHBOX_ID)

try:
    
    # Проверить доступность марки для продажи
    setmark.mark_is_available_for_sale(mark_data)
    
    # Добавить марку в резерв по заказу
    setmark.add_reserve_mark(order_num, mark_data)
    
    # Подтвердить возврат резерва
    setmark.confirm_return_reserve([mark_data])

    # Очистить резерв всех марок по заказу
    setmark.remove_reserve_by_order_num(order_num)
    
    # Проверить доступность марки для продажи
    setmark.mark_is_available_for_sale(mark_data2)

except SetmarkException as e:
    # Обработка ошибки резервирования марки
    logger.debug(e)

```

## Документация по СетМарк
- [SetMark ◾️ Продажа и возврат АМ/КМ сторонним кассовым ПО, с фиксацией статуса в SM](https://crystals.atlassian.net/wiki/spaces/SR10SUPPORT/pages/3259629579/SetMark+SM)
- [SetMark ◾️ API для интеграции с ERP](https://crystals.atlassian.net/wiki/spaces/SR10SUPPORT/pages/785940525/SetMark+API+ERP#SetMark%E2%97%BE%EF%B8%8FAPI%D0%B4%D0%BB%D1%8F%D0%B8%D0%BD%D1%82%D0%B5%D0%B3%D1%80%D0%B0%D1%86%D0%B8%D0%B8%D1%81ERP-%D0%97%D0%B0%D0%BF%D1%80%D0%BE%D1%81%D1%81%D1%82%D0%B0%D1%82%D1%83%D1%81%D0%B0%D0%BC%D0%B0%D1%80%D0%BA%D0%B8)