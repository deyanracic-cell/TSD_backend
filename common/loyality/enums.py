import enum


class DeliveryMethods(str, enum.Enum):
    SELF = "SELF"
    COURIER = "COURIER"
    MARKETPLACE_COURIER = "MARKETPLACE_COURIER"


class PaymentMethods(str, enum.Enum):
    FPS = "FPS"
    CARD_TO_COURIER = "CARD_TO_COURIER"
    CARD_ONLINE = "CARD_ONLINE"
    CASH = "CASH"
    MARKETPLACE = "MARKETPLACE"


class ReplacementMethods(str, enum.Enum):
    CALL_OTHERWISE_REPLACE = "CALL_OTHERWISE_REPLACE"
    CALL_OTHERWISE_REMOVE = "CALL_OTHERWISE_REMOVE"
    REPLACE = "REPLACE"
    REMOVE = "REMOVE"


class PaymentStatus(str, enum.Enum):
    WAIT = "WAIT"
    HOLD = "HOLD"
    DONE = "DONE"
    REJECT = "REJECT"
    CANCEL = "CANCEL"
    REFUND = "REFUND"


class OrderSource(str, enum.Enum):
    YANDEX_EATS = "yandex_eats"
    KUPER = "kuper"
    ESHOP = "eshop"


class OrderStatus(str, enum.Enum):
    NEW = "NEW"
    PAID = "PAID"
    PICKING_WAIT = "PICKING_WAIT"
    PICKING = "PICKING"
    DELIVERY_WAIT = "DELIVERY_WAIT"
    ISSUE_WAIT = "ISSUE_WAIT"
    DELIVERING = "DELIVERING"
    DELIVERED = "DELIVERED"
    CANCELED = "CANCELED"
    DONE = "DONE"


class OrderProcessingStatus(str, enum.Enum):
    DONE = "DONE"
    PROCESSING = "PROCESSING"
    ERROR = "ERROR"
