from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from app.models import MenuItem
from app.schemas import MenuItemRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "name": "Vegetable Bowl",
        "category": "main",
        "price": Decimal("12.50"),
        "is_active": True,
    }


def test_read_orm_attributes_without_database_or_mutation(payload):
    payload.update(name="  Café Bowl  ", category=" Main ", is_active=False)
    menu_item = MenuItem(**payload)
    before = {field: getattr(menu_item, field) for field in payload}
    response = MenuItemRead.model_validate(menu_item)
    assert json.loads(response.model_dump_json()) == {
        **payload, "price": "12.50",
    }
    assert {field: getattr(menu_item, field) for field in payload} == before
    assert menu_item.price is payload["price"]


@pytest.mark.parametrize(("price", "expected"), [
    ("0", "0.00"),
    ("-0.00", "0.00"),
    ("0.01", "0.01"),
    ("12.3", "12.30"),
    ("1.230", "1.23"),
    ("99999999.99", "99999999.99"),
])
def test_price_preserves_decimal_and_serializes_two_places(payload, price, expected):
    payload["price"] = Decimal(price)
    response = MenuItemRead(**payload)
    assert isinstance(response.model_dump()["price"], Decimal)
    assert response.model_dump()["price"] == Decimal(price)
    assert response.model_dump(mode="json")["price"] == expected
    assert json.loads(response.model_dump_json())["price"] == expected


@pytest.mark.parametrize("price", [
    Decimal("-0.01"), Decimal("100000000"), Decimal("0.001"),
    Decimal("99999999.999"), Decimal("NaN"), Decimal("Infinity"),
    Decimal("-Infinity"), None, True, 1.25, "12.50",
])
def test_price_rejects_invalid_or_non_decimal_python_values(payload, price):
    payload["price"] = price
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload)
    assert error.value.errors()[0]["loc"] == ("price",)


@pytest.mark.parametrize("field", ["id", "restaurant_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1", None])
def test_ids_require_positive_postgresql_integers(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_ids_accept_maximum_postgresql_integer(payload):
    payload.update(id=2147483647, restaurant_id=2147483647)
    response = MenuItemRead(**payload)
    assert response.id == response.restaurant_id == 2147483647


@pytest.mark.parametrize(("field", "value"), [
    ("name", "é" * 150), ("category", "c" * 100),
    ("name", "  Vegetable Bowl  "), ("category", " Custom Category "),
    ("name", ""), ("category", ""),
])
def test_read_preserves_stored_text_within_model_limits(payload, field, value):
    # The database has no nonblank check; a read must not silently clean its data.
    payload[field] = value
    assert getattr(MenuItemRead(**payload), field) == value


@pytest.mark.parametrize(("field", "value"), [
    ("name", "x" * 151), ("category", "x" * 101),
])
def test_read_rejects_overlong_strings(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["name", "category"])
@pytest.mark.parametrize("value", [None, 123, True, b"main"])
def test_read_requires_actual_strings(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("value", [True, False])
def test_active_and_inactive_flags_are_preserved(payload, value):
    payload["is_active"] = value
    assert MenuItemRead(**payload).model_dump(mode="json")["is_active"] is value


@pytest.mark.parametrize("value", [None, 0, 1, "true", "false"])
def test_active_flag_rejects_coercion(payload, value):
    payload["is_active"] = value
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload)
    assert error.value.errors()[0]["loc"] == ("is_active",)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "name", "category", "price", "is_active",
])
def test_saved_record_requires_every_field(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_extra_dictionary_fields_are_rejected(payload):
    with pytest.raises(ValidationError) as error:
        MenuItemRead(**payload, food_cost="10.00")
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_json_response_round_trip_preserves_decimal(payload):
    response = MenuItemRead(**payload)
    restored = MenuItemRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert isinstance(restored.price, Decimal)


def test_serialization_schema_describes_actual_json_types():
    schema = MenuItemRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "name", "category", "price", "is_active",
    }
    assert schema["additionalProperties"] is False
    assert schema["properties"]["price"]["type"] == "string"
    assert schema["properties"]["is_active"]["type"] == "boolean"
    assert schema["properties"]["name"]["maxLength"] == 150
    assert schema["properties"]["category"]["maxLength"] == 100
    for field in ["id", "restaurant_id"]:
        assert schema["properties"][field]["type"] == "integer"
        assert schema["properties"][field]["exclusiveMinimum"] == 0
        assert schema["properties"][field]["maximum"] == 2147483647
