from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from app.models import RecipeItem
from app.schemas import RecipeItemRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "menu_item_id": 3,
        "ingredient_id": 4,
        "quantity_required": Decimal("150.0000"),
    }


def test_read_orm_attributes_without_database_or_mutation(payload):
    recipe_item = RecipeItem(**payload)
    before = {field: getattr(recipe_item, field) for field in payload}
    response = RecipeItemRead.model_validate(recipe_item)
    assert json.loads(response.model_dump_json()) == {
        **payload, "quantity_required": "150.0000",
    }
    assert {field: getattr(recipe_item, field) for field in payload} == before
    assert recipe_item.quantity_required is payload["quantity_required"]


@pytest.mark.parametrize(("quantity", "expected"), [
    ("0.0001", "0.0001"),
    ("12.3", "12.3000"),
    ("1.23450", "1.2345"),
    ("150", "150.0000"),
    ("99999999.9999", "99999999.9999"),
])
def test_quantity_preserves_decimal_and_serializes_four_places(payload, quantity, expected):
    payload["quantity_required"] = Decimal(quantity)
    response = RecipeItemRead(**payload)
    assert isinstance(response.model_dump()["quantity_required"], Decimal)
    assert response.model_dump()["quantity_required"] == Decimal(quantity)
    assert response.model_dump(mode="json")["quantity_required"] == expected
    assert json.loads(response.model_dump_json())["quantity_required"] == expected


@pytest.mark.parametrize("quantity", [
    Decimal("0"), Decimal("-0.0000"), Decimal("-0.0001"),
    Decimal("100000000"), Decimal("0.00001"), Decimal("99999999.99999"),
    Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity"),
    None, True, 1.25, "150.0000", 150,
])
def test_quantity_rejects_nonpositive_invalid_or_non_decimal_values(payload, quantity):
    payload["quantity_required"] = quantity
    with pytest.raises(ValidationError) as error:
        RecipeItemRead(**payload)
    assert error.value.errors()[0]["loc"] == ("quantity_required",)


@pytest.mark.parametrize("field", ["id", "restaurant_id", "menu_item_id", "ingredient_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1", None])
def test_ids_require_positive_postgresql_integers(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        RecipeItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_ids_accept_maximum_postgresql_integer(payload):
    fields = ["id", "restaurant_id", "menu_item_id", "ingredient_id"]
    for field in fields:
        payload[field] = 2147483647
    response = RecipeItemRead(**payload)
    assert all(getattr(response, field) == 2147483647 for field in fields)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "menu_item_id", "ingredient_id", "quantity_required",
])
def test_saved_record_requires_every_field(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        RecipeItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_extra_dictionary_fields_are_rejected(payload):
    with pytest.raises(ValidationError) as error:
        RecipeItemRead(**payload, food_cost="10.00")
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_json_response_round_trip_preserves_decimal(payload):
    response = RecipeItemRead(**payload)
    restored = RecipeItemRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert isinstance(restored.quantity_required, Decimal)


def test_serialization_schema_describes_actual_json_types():
    schema = RecipeItemRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "menu_item_id", "ingredient_id", "quantity_required",
    }
    assert schema["additionalProperties"] is False
    assert schema["properties"]["quantity_required"]["type"] == "string"
    for field in ["id", "restaurant_id", "menu_item_id", "ingredient_id"]:
        assert schema["properties"][field]["type"] == "integer"
        assert schema["properties"][field]["exclusiveMinimum"] == 0
        assert schema["properties"][field]["maximum"] == 2147483647
