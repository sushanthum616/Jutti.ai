from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from app.models import Ingredient
from app.schemas import IngredientRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "name": "Rice",
        "unit": "grams",
        "unit_cost": Decimal("0.0030"),
        "is_active": True,
    }


def test_read_orm_attributes_without_database_or_mutation(payload):
    payload.update(name="  Café rice  ", unit=" Grams ", is_active=False)
    ingredient = Ingredient(**payload)
    before = {field: getattr(ingredient, field) for field in payload}
    response = IngredientRead.model_validate(ingredient)
    assert json.loads(response.model_dump_json()) == {
        **payload, "unit_cost": "0.0030",
    }
    assert {field: getattr(ingredient, field) for field in payload} == before
    assert ingredient.unit_cost is payload["unit_cost"]


@pytest.mark.parametrize(("cost", "expected"), [
    ("0", "0.0000"),
    ("-0.0000", "0.0000"),
    ("0.0001", "0.0001"),
    ("12.3", "12.3000"),
    ("1.23450", "1.2345"),
    ("99999999.9999", "99999999.9999"),
])
def test_cost_preserves_decimal_and_serializes_four_places(payload, cost, expected):
    payload["unit_cost"] = Decimal(cost)
    response = IngredientRead(**payload)
    assert isinstance(response.model_dump()["unit_cost"], Decimal)
    assert response.model_dump()["unit_cost"] == Decimal(cost)
    assert response.model_dump(mode="json")["unit_cost"] == expected
    assert json.loads(response.model_dump_json())["unit_cost"] == expected


@pytest.mark.parametrize("cost", [
    Decimal("-0.0001"), Decimal("100000000"), Decimal("0.00001"),
    Decimal("99999999.99999"), Decimal("NaN"), Decimal("Infinity"),
    Decimal("-Infinity"), None, True, 1.25, "0.0030",
])
def test_cost_rejects_invalid_or_non_decimal_python_values(payload, cost):
    payload["unit_cost"] = cost
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload)
    assert error.value.errors()[0]["loc"] == ("unit_cost",)


@pytest.mark.parametrize("field", ["id", "restaurant_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1", None])
def test_ids_require_positive_postgresql_integers(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_ids_accept_maximum_postgresql_integer(payload):
    payload.update(id=2147483647, restaurant_id=2147483647)
    response = IngredientRead(**payload)
    assert response.id == response.restaurant_id == 2147483647


@pytest.mark.parametrize(("field", "value"), [
    ("name", "é" * 150), ("unit", "u" * 50),
    ("name", "  Rice  "), ("unit", " Custom Unit "),
    ("name", ""), ("unit", ""),
])
def test_read_preserves_stored_text_within_model_limits(payload, field, value):
    # The database has no nonblank check; a read must not silently clean its data.
    payload[field] = value
    assert getattr(IngredientRead(**payload), field) == value


@pytest.mark.parametrize(("field", "value"), [
    ("name", "x" * 151), ("unit", "x" * 51),
])
def test_read_rejects_overlong_strings(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["name", "unit"])
@pytest.mark.parametrize("value", [None, 123, True, b"grams"])
def test_read_requires_actual_strings(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("value", [True, False])
def test_active_and_inactive_flags_are_preserved(payload, value):
    payload["is_active"] = value
    assert IngredientRead(**payload).model_dump(mode="json")["is_active"] is value


@pytest.mark.parametrize("value", [None, 0, 1, "true", "false"])
def test_active_flag_rejects_coercion(payload, value):
    payload["is_active"] = value
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload)
    assert error.value.errors()[0]["loc"] == ("is_active",)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "name", "unit", "unit_cost", "is_active",
])
def test_saved_record_requires_every_field(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_extra_dictionary_fields_are_rejected(payload):
    with pytest.raises(ValidationError) as error:
        IngredientRead(**payload, quantity_on_hand="10.0000")
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_json_response_round_trip_preserves_decimal(payload):
    response = IngredientRead(**payload)
    restored = IngredientRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert isinstance(restored.unit_cost, Decimal)


def test_serialization_schema_describes_actual_json_types():
    schema = IngredientRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "name", "unit", "unit_cost", "is_active",
    }
    assert schema["additionalProperties"] is False
    assert schema["properties"]["unit_cost"]["type"] == "string"
    assert schema["properties"]["is_active"]["type"] == "boolean"
    assert schema["properties"]["name"]["maxLength"] == 150
    assert schema["properties"]["unit"]["maxLength"] == 50
    for field in ["id", "restaurant_id"]:
        assert schema["properties"][field]["type"] == "integer"
        assert schema["properties"][field]["exclusiveMinimum"] == 0
        assert schema["properties"][field]["maximum"] == 2147483647
