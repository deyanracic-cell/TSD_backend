from common.api1c.utils import (
    encode_barcode_to_base64_for_1c,
    is_barcode_need_encode_in_base64,
)


def test_encode_barcode_to_base64():
    assert (
        encode_barcode_to_base64_for_1c("0104640013510187215laGZp-MpfSA)\u001d93aIc")
        == "MDEwNDY0MDAxMzUxMDE4NzIxNWxhR1pwLU1wZlNBKR05M2FJYw=="
    )

    # Замена "/"" на "-""
    # c3ViamVjdHM/X2Q9MQ==
    assert encode_barcode_to_base64_for_1c("subjects?_d=1") == "c3ViamVjdHM-X2Q9MQ=="

    # Py9gfj8+PE1OQlY=
    # Замена "+" на "*"
    assert encode_barcode_to_base64_for_1c("?/`~?><MNBV") == "Py9gfj8*PE1OQlY="


def test_is_barcode_need_encode_in_base64():
    assert is_barcode_need_encode_in_base64("123456") is False
    assert is_barcode_need_encode_in_base64("123456789012345") is False
    assert is_barcode_need_encode_in_base64("\u001d123") is True
    assert is_barcode_need_encode_in_base64("1\u001d23") is True
    assert is_barcode_need_encode_in_base64("123\u001d") is True

    # Реальная марка честного знака
    assert (
        is_barcode_need_encode_in_base64("0104640013510187215laGZp-MpfSA)\u001d93aIc3")
        is True
    )
    assert is_barcode_need_encode_in_base64("0104640013510187215laGZp-MpfSA)") is False
