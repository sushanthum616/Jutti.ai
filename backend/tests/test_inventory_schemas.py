from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from app.models import Inventory
from app.schemas import InventoryRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "ingredient_id": 3,
        "quantity_on_hand": Decimal("10000.0000"),
        "updated_at": datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc),
    }


def test_read_orm_attributes_without_database_or_mutation(payload):
    local_stamp = datetime(
        2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45))
    )
    payload["updated_at"] = local_stamp
    inventory = Inventory(**payload)
    response = InventoryRead.model_validate(inventory)

    assert response.updated_at.tzinfo is timezone.utc
    assert json.loads(response.model_dump_json()) == {
        "id": 1,
        "restaurant_id": 2,
        "ingredient_id": 3,
        "quantity_on_hand": "10000.0000",
        "updated_at": "2026-01-15T18:30:00Z",
    }
    assert inventory.updated_at is local_stamp
    assert inventory.quantity_on_hand is payload["quantity_on_hand"]


@pytest.mark.parametrize(("quantity", "expected"), [
    ("0", "0.0000"),
    ("-0.0000", "0.0000"),
    ("0.0001", "0.0001"),
    ("12.3", "12.3000"),
    ("1.23450", "1.2345"),
    ("99999999.9999", "99999999.9999"),
])
def test_quantity_preserves_decimal_and_serializes_four_places(payload, quantity, expected):
    payload["quantity_on_hand"] = Decimal(quantity)
    response = InventoryRead(**payload)
    assert isinstance(response.model_dump()["quantity_on_hand"], Decimal)
    assert response.model_dump()["quantity_on_hand"] == Decimal(quantity)
    assert response.model_dump(mode="json")["quantity_on_hand"] == expected
    assert json.loads(response.model_dump_json())["quantity_on_hand"] == expected


@pytest.mark.parametrize("quantity", [
    Decimal("-0.0001"), Decimal("100000000"), Decimal("0.00001"),
    Decimal("99999999.99999"), Decimal("NaN"), Decimal("Infinity"),
    Decimal("-Infinity"), None, True, 1.25,
])
def test_quantity_rejects_invalid_or_lossy_values(payload, quantity):
    payload["quantity_on_hand"] = quantity
    with pytest.raises(ValidationError) as error:
        InventoryRead(**payload)
    assert error.value.errors()[0]["loc"] == ("quantity_on_hand",)


@pytest.mark.parametrize("field", ["id", "restaurant_id", "ingredient_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1", None])
def test_ids_require_positive_postgresql_integers(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        InventoryRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_ids_accept_maximum_postgresql_integer(payload):
    for field in ["id", "restaurant_id", "ingredient_id"]:
        payload[field] = 2147483647
    response = InventoryRead(**payload)
    assert (response.id, response.restaurant_id, response.ingredient_id) == (
        2147483647, 2147483647, 2147483647,
    )


@pytest.mark.parametrize("stamp", [None, datetime(2026, 1, 15), "2026-01-15T18:30:00"])
def test_updated_at_rejects_null_or_naive_values(payload, stamp):
    payload["updated_at"] = stamp
    with pytest.raises(ValidationError) as error:
        InventoryRead(**payload)
    assert error.value.errors()[0]["loc"] == ("updated_at",)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "ingredient_id", "quantity_on_hand", "updated_at",
])
def test_saved_record_requires_every_field(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        InventoryRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_extra_dictionary_fields_are_rejected(payload):
    with pytest.raises(ValidationError) as error:
        InventoryRead(**payload, stock_value="100.00")
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_serialization_schema_describes_actual_json_types():
    schema = InventoryRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "ingredient_id", "quantity_on_hand", "updated_at",
    }
    assert schema["additionalProperties"] is False
    assert schema["properties"]["quantity_on_hand"]["type"] == "string"
    assert schema["properties"]["updated_at"]["format"] == "date-time"
    for field in ["id", "restaurant_id", "ingredient_id"]:
        assert schema["properties"][field]["type"] == "integer"
        assert schema["properties"][field]["exclusiveMinimum"] == 0
        assert schema["properties"][field]["maximum"] == 2147483647
