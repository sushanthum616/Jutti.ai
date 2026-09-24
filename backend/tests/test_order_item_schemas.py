from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from app.models import MenuItem, OrderItem
from app.schemas import OrderItemRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "order_id": 3,
        "menu_item_id": 4,
        "quantity": 2,
        "sale_price": Decimal("11.50"),
    }


def test_read_orm_without_database_preserves_captured_price_and_quantity(payload):
    row = OrderItem(**payload)
    before = {field: getattr(row, field) for field in payload}
    response = OrderItemRead.model_validate(row)
    assert json.loads(response.model_dump_json()) == {**payload, "sale_price": "11.50"}
    assert {field: getattr(row, field) for field in payload} == before
    assert row.sale_price is payload["sale_price"]
    # The response is the captured unit price, not 2 * 11.50 or a menu lookup.
    assert response.sale_price == Decimal("11.50")
    assert "line_total" not in response.model_dump()


def test_current_menu_price_is_not_substituted_for_captured_price(payload):
    menu = MenuItem(id=4, restaurant_id=2, name="Bowl", category="Main", price=Decimal("12.00"))
    row = OrderItem(**payload)
    first = OrderItemRead.model_validate(row)
    menu.price = Decimal("15.00")
    second = OrderItemRead.model_validate(row)
    assert first == second
    assert second.model_dump(mode="json")["sale_price"] == "11.50"
    assert menu.price == Decimal("15.00")


@pytest.mark.parametrize(("price", "expected"), [
    ("0", "0.00"), ("-0.00", "0.00"), ("0.01", "0.01"),
    ("12.3", "12.30"), ("1.2300", "1.23"), ("99999999.99", "99999999.99"),
])
def test_sale_price_preserves_decimal_and_serializes_two_places(payload, price, expected):
    payload["sale_price"] = Decimal(price)
    response = OrderItemRead(**payload)
    assert isinstance(response.model_dump()["sale_price"], Decimal)
    assert response.model_dump()["sale_price"] == Decimal(price)
    assert response.model_dump(mode="json")["sale_price"] == expected
    assert json.loads(response.model_dump_json())["sale_price"] == expected


@pytest.mark.parametrize("price", [
    Decimal("-0.01"), Decimal("100000000"), Decimal("0.001"),
    Decimal("99999999.999"), Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity"),
    None, True, 1, 1.25, "11.50",
])
def test_sale_price_rejects_invalid_or_non_decimal_python_values(payload, price):
    payload["sale_price"] = price
    with pytest.raises(ValidationError) as error:
        OrderItemRead(**payload)
    assert error.value.errors()[0]["loc"] == ("sale_price",)


@pytest.mark.parametrize("field", ["id", "restaurant_id", "order_id", "menu_item_id", "quantity"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1", None])
def test_ids_and_quantity_require_positive_postgresql_integers(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        OrderItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_maximum_integer_values_are_accepted(payload):
    fields = ["id", "restaurant_id", "order_id", "menu_item_id", "quantity"]
    for field in fields:
        payload[field] = 2147483647
    response = OrderItemRead(**payload)
    assert all(getattr(response, field) == 2147483647 for field in fields)
    assert type(response.model_dump(mode="json")["quantity"]) is int


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "order_id", "menu_item_id", "quantity", "sale_price",
])
def test_saved_response_requires_every_field(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        OrderItemRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize(("field", "value"), [
    ("line_total", "23.00"), ("name", "Bowl"), ("current_price", "12.00"),
])
def test_extra_dictionary_fields_are_rejected(payload, field, value):
    with pytest.raises(ValidationError) as error:
        OrderItemRead(**payload, **{field: value})
    assert error.value.errors()[0]["loc"] == (field,)
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_json_response_round_trip_preserves_decimal_and_integer_quantity(payload):
    response = OrderItemRead(**payload)
    restored = OrderItemRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert isinstance(restored.sale_price, Decimal)
    assert type(restored.quantity) is int


def test_serialization_schema_describes_actual_response_types():
    schema = OrderItemRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "order_id", "menu_item_id", "quantity", "sale_price",
    }
    assert schema["additionalProperties"] is False
    assert schema["properties"]["sale_price"]["type"] == "string"
    for field in ["id", "restaurant_id", "order_id", "menu_item_id", "quantity"]:
        assert schema["properties"][field]["type"] == "integer"
        assert schema["properties"][field]["exclusiveMinimum"] == 0
        assert schema["properties"][field]["maximum"] == 2147483647
