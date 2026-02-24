import base64


def encode_barcode_to_base64_for_1c(barcode: str) -> str:
    """Кодирует строку штрихкода в base64 с заменой спецсимволов, которые нельзя передать в API 1С через адресную строку.

    Args:
        barcode (str): кодируемый штрихкод

    Returns:
        str: штрихкод закодированный в base64 с заменой спец символо.
    """
    barcode_base64 = base64.b64encode(barcode.encode("utf-8")).decode("utf-8")
    barcode_base64 = barcode_base64.replace("+", "*")
    barcode_base64 = barcode_base64.replace("/", "-")

    return barcode_base64


def is_barcode_need_encode_in_base64(barcode: str) -> bool:
    """Проверяет необходимость упаковки штрихкода в base64 для передачи в АПИ 1С.

    Args:
        barcode (str): проверяемый штрихкод.

    Returns:
        bool: True, если требуется кодирование в base64.
    """
    gs1 = "\u001d"
    return gs1 in barcode
