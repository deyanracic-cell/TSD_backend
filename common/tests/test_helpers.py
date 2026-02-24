from common import helpers


def test_get_first_or_none():
    assert helpers.get_first_or_none([]) is None
    assert helpers.get_first_or_none([1]) == 1
    assert helpers.get_first_or_none([3, 1]) == 3

    assert helpers.get_first_or_none(tuple()) is None
    assert helpers.get_first_or_none((3, 1)) == 3

    assert helpers.get_first_or_none(range(3, 5)) == 3
    assert helpers.get_first_or_none(range(0)) is None

    assert helpers.get_first_or_none({}) is None
    assert helpers.get_first_or_none({"one": 1, "two": 2}) == "one"

    assert helpers.get_first_or_none("") is None
    assert helpers.get_first_or_none("one") == "o"


def test_to_snake_case():
    assert helpers.to_snake_case("camel2_camel2_case") == "camel2_camel2_case"
    assert helpers.to_snake_case("getHTTPResponseCode") == "get_http_response_code"
    assert helpers.to_snake_case("HTTPResponseCodeXYZ") == "http_response_code_xyz"
    assert helpers.to_snake_case("_test_Method") == "_test_method"
    assert helpers.to_snake_case("_Camel_Case") == "_camel_case"


def test_convert_keys_to_snake_case():
    camel_case_dict = {
        "firstName": "John",
        "lastName": "Doe",
        "addressDetails": {
            "streetName": "123 Main Street",
            "zipCode": "10001",
        },
    }

    result_dict = helpers.convert_keys_to_snake_case(camel_case_dict)
    assert result_dict.get("firstName", None) is None
    assert result_dict.get("first_name", None) is not None

    assert result_dict.get("addressDetails", None) is None
    assert result_dict.get("address_details", None) is not None

    assert result_dict.get("address_details", {}).get("street_name") is not None
    assert (
        result_dict.get("address_details", {}).get("street_name") == "123 Main Street"
    )
