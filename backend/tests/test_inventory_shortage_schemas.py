from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext
import json

import pytest
from pydantic import ValidationError

from app.schemas import (
    InventoryShortageItem, InventoryShortageRead, InventoryShortageRequest, PlannedMenuItem,
)


@pytest.fixture
def payload():
    return {
        "restaurant_id": 1,
        "calculation_basis": "current_recipes_and_saved_stock",
        "items": [{"menu_item_id": 1, "quantity": 40}, {"menu_item_id": 2, "quantity": 10}],
        "ingredients": [{
            "ingredient_id": 1, "name": "Rice", "unit": "grams",
            "required_quantity": Decimal("7000"),
            "quantity_on_hand": Decimal("5000"),
            "shortage_quantity": Decimal("2000"),
            "stock_updated_at": datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
            "status": "shortage",
        }],
    }


def test_request_preserves_explicit_menu_plan():
    data = {"items": [{"menu_item_id": 1, "quantity": 40}, {"menu_item_id": 2, "quantity": 10}]}
    assert InventoryShortageRequest(**data).model_dump() == data


@pytest.mark.parametrize("count", [1, 100])
def test_plan_supports_one_through_100_distinct_items(count):
    items = [{"menu_item_id": i, "quantity": 2147483647} for i in range(1, count + 1)]
    assert len(InventoryShortageRequest(items=items).items) == count


@pytest.mark.parametrize("items", [
    [], None, "plan", [{"menu_item_id": 1, "quantity": 1}] * 2,
    [{"menu_item_id": i, "quantity": 1} for i in range(1, 102)],
])
def test_invalid_or_unbounded_plans_are_rejected(items):
    with pytest.raises(ValidationError):
        InventoryShortageRequest(items=items)


@pytest.mark.parametrize("field", ["menu_item_id", "quantity"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_plan_ids_and_quantities_are_strict_positive_integers(field, value):
    row = {"menu_item_id": 1, "quantity": 1, field: value}
    with pytest.raises(ValidationError):
        PlannedMenuItem(**row)


@pytest.mark.parametrize("field", ["menu_item_id", "quantity"])
def test_plan_fields_cannot_be_omitted(field):
    row = {"menu_item_id": 1, "quantity": 1}
    del row[field]
    with pytest.raises(ValidationError):
        PlannedMenuItem(**row)


def test_request_rejects_implicit_forecast_and_client_stock():
    for extra in [{"restaurant_id": 1}, {"forecast": True}, {"quantity_on_hand": "5000"}]:
        with pytest.raises(ValidationError):
            InventoryShortageRequest(items=[{"menu_item_id": 1, "quantity": 1}], **extra)
    with pytest.raises(ValidationError):
        PlannedMenuItem(menu_item_id=1, quantity=1, unit="grams")


def test_response_preserves_input_and_exact_wire_values(payload):
    before = deepcopy(payload)
    result = InventoryShortageRead(**payload)
    encoded = json.loads(result.model_dump_json())
    assert encoded["items"] == payload["items"]
    assert encoded["ingredients"][0] == {
        "ingredient_id": 1, "name": "Rice", "unit": "grams",
        "required_quantity": "7000.0000", "quantity_on_hand": "5000.0000",
        "shortage_quantity": "2000.0000", "stock_updated_at": "2026-01-15T18:00:00Z",
        "status": "shortage",
    }
    assert payload == before
    assert InventoryShortageRead.model_validate_json(result.model_dump_json()) == result


def test_missing_balance_is_unknown_and_recorded_zero_is_known(payload):
    row = payload["ingredients"][0]
    row.update(status="unknown_stock", quantity_on_hand=None, shortage_quantity=None, stock_updated_at=None)
    unknown = InventoryShortageRead(**payload).model_dump(mode="json")["ingredients"][0]
    assert unknown["required_quantity"] == "7000.0000"
    assert unknown["quantity_on_hand"] is unknown["shortage_quantity"] is unknown["stock_updated_at"] is None
    row.update(status="shortage", quantity_on_hand=Decimal("0"), shortage_quantity=Decimal("7000"),
               stock_updated_at=datetime(2026, 1, 15, tzinfo=timezone.utc))
    known = InventoryShortageRead(**payload).model_dump(mode="json")["ingredients"][0]
    assert known["quantity_on_hand"] == "0.0000"
    assert known["shortage_quantity"] == "7000.0000"


@pytest.mark.parametrize("on_hand", ["7000", "8000"])
def test_sufficient_stock_accepts_exact_balance_or_surplus(payload, on_hand):
    row = payload["ingredients"][0]
    row.update(quantity_on_hand=Decimal(on_hand), shortage_quantity=Decimal("-0.0000"), status="sufficient")
    assert InventoryShortageRead(**payload).model_dump(mode="json")["ingredients"][0]["shortage_quantity"] == "0.0000"


@pytest.mark.parametrize("field", ["quantity_on_hand", "shortage_quantity", "stock_updated_at"])
def test_unknown_state_rejects_fabricated_known_values(payload, field):
    row = payload["ingredients"][0]
    saved_value = row[field]
    row.update(status="unknown_stock", quantity_on_hand=None, shortage_quantity=None, stock_updated_at=None)
    row[field] = saved_value
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize("field", ["quantity_on_hand", "shortage_quantity", "stock_updated_at"])
@pytest.mark.parametrize("omit", [False, True])
def test_known_state_requires_every_balance_field(payload, field, omit):
    row = payload["ingredients"][0]
    if omit:
        del row[field]
    else:
        row[field] = None
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize("changes", [
    {"status": "sufficient"},
    {"status": "sufficient", "quantity_on_hand": Decimal("8000")},
    {"status": "shortage", "quantity_on_hand": Decimal("7000")},
    {"status": "shortage", "shortage_quantity": Decimal("0")},
    {"status": "shortage", "shortage_quantity": Decimal("7001")},
    {"status": "available"}, {"status": None},
])
def test_contradictory_stock_states_are_rejected(payload, changes):
    payload["ingredients"][0].update(changes)
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize("field", ["required_quantity", "quantity_on_hand", "shortage_quantity"])
@pytest.mark.parametrize("value", [
    Decimal("-1"), Decimal("0.00001"), Decimal("NaN"), Decimal("sNaN"),
    Decimal("Infinity"), 1.25, "1.2500", True,
])
def test_quantities_reject_invalid_precision_nonfinite_values_and_python_coercion(payload, field, value):
    payload["ingredients"][0][field] = value
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


def test_required_quantity_is_positive_and_saved_stock_respects_its_column_bound(payload):
    payload["ingredients"][0]["required_quantity"] = Decimal("0")
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)
    payload["ingredients"][0].update(required_quantity=Decimal("7000"), quantity_on_hand=Decimal("100000000"))
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_large_aggregate_serialization_is_exact_without_changing_decimal_context(payload, precision):
    row = payload["ingredients"][0]
    row.update(required_quantity=Decimal("429496729399570503.2706"),
               quantity_on_hand=Decimal("0"),
               shortage_quantity=Decimal("429496729399570503.270600"))
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy(), context.traps.copy())
        wire = InventoryShortageRead(**payload).model_dump(mode="json")["ingredients"][0]
        assert wire["required_quantity"] == wire["shortage_quantity"] == "429496729399570503.2706"
        assert (context.prec, context.flags, context.traps) == before


def test_timestamp_normalizes_to_utc_and_naive_timestamp_is_rejected(payload):
    payload["ingredients"][0]["stock_updated_at"] = datetime.fromisoformat("2026-01-15T10:00:00-08:00")
    row = InventoryShortageRead(**payload).model_dump(mode="json")["ingredients"][0]
    assert row["stock_updated_at"] == "2026-01-15T18:00:00Z"
    payload["ingredients"][0]["stock_updated_at"] = datetime(2026, 1, 15)
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize("field", ["restaurant_id", "calculation_basis", "items", "ingredients"])
def test_top_level_response_fields_are_required(payload, field):
    del payload[field]
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize("value", [0, True, "1", 2147483648])
@pytest.mark.parametrize("field", ["restaurant_id", "ingredient_id"])
def test_response_identifiers_are_validated(payload, value, field):
    target = payload if field == "restaurant_id" else payload["ingredients"][0]
    target[field] = value
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


@pytest.mark.parametrize(("field", "value"), [
    ("name", 5), ("name", "x" * 151), ("unit", ""), ("unit", " "), ("unit", "x" * 51),
])
def test_invalid_ingredient_text_is_rejected(payload, field, value):
    payload["ingredients"][0][field] = value
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


def test_empty_or_duplicate_ingredient_results_are_rejected(payload):
    payload["ingredients"].append(deepcopy(payload["ingredients"][0]))
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)
    payload["ingredients"] = []
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


def test_response_rejects_unimplemented_claims(payload):
    payload["calculation_basis"] = "ml_forecast"
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)
    payload["calculation_basis"] = "current_recipes_and_saved_stock"
    for extra in ["purchase_cost", "stock_deducted", "forecast_version"]:
        with pytest.raises(ValidationError):
            InventoryShortageRead(**payload, **{extra: True})
    payload["ingredients"][0]["supplier"] = "test"
    with pytest.raises(ValidationError):
        InventoryShortageRead(**payload)


def test_json_schema_explains_required_nullables_and_string_quantities():
    request = InventoryShortageRequest.model_json_schema()
    assert request["required"] == ["items"]
    assert request["properties"]["items"]["minItems"] == 1
    assert request["properties"]["items"]["maxItems"] == 100
    assert request["additionalProperties"] is False
    schema = InventoryShortageRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {"items", "restaurant_id", "calculation_basis", "ingredients"}
    assert schema["properties"]["calculation_basis"]["const"] == "current_recipes_and_saved_stock"
    row = schema["$defs"]["InventoryShortageItem"]
    assert set(row["required"]) == {
        "ingredient_id", "name", "unit", "required_quantity", "quantity_on_hand",
        "shortage_quantity", "stock_updated_at", "status",
    }
    assert row["properties"]["required_quantity"]["type"] == "string"
    for field in ["quantity_on_hand", "shortage_quantity"]:
        assert {s["type"] for s in row["properties"][field]["anyOf"]} == {"string", "null"}
