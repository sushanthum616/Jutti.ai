from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext
import json

import pytest
from pydantic import ValidationError

from app.schemas import (
    InventoryLowStockBalance, InventoryLowStockIngredient, InventoryLowStockItem,
    InventoryLowStockRead, InventoryLowStockThreshold,
)


STAMP = datetime(2026, 1, 15, tzinfo=timezone.utc)


def ingredient(**changes):
    return dict(id=1, restaurant_id=1, name="Rice", unit="grams", is_active=True, **changes)


def item():
    return dict(ingredient_id=1, name="Rice", unit="grams", is_active=True,
                quantity_on_hand=Decimal("0"), stock_updated_at=STAMP,
                threshold_quantity=Decimal("0"), threshold_unit="grams", status="low_stock")


@pytest.mark.parametrize("model,data", [
    (InventoryLowStockIngredient, ingredient()),
    (InventoryLowStockThreshold, dict(restaurant_id=1, ingredient_id=1, threshold_quantity=Decimal("0"), unit="grams")),
    (InventoryLowStockBalance, dict(id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("0"), updated_at=STAMP)),
    (InventoryLowStockItem, item()),
    (InventoryLowStockRead, dict(restaurant_id=1, calculation_basis="saved_stock_and_configured_thresholds", ingredients=())),
])
def test_all_models_are_frozen_forbid_extras_and_revalidate_instances(model, data):
    value = model(**data)
    field = next(iter(data))
    with pytest.raises(ValidationError):
        setattr(value, field, data[field])
    with pytest.raises(ValidationError):
        model(**data, unexpected=True)
    with pytest.raises(ValidationError):
        model.model_validate(value.model_copy(update={field: None}))


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
@pytest.mark.parametrize("field", ["id", "restaurant_id"])
def test_strict_ingredient_ids(field, value):
    data = ingredient()
    data[field] = value
    with pytest.raises(ValidationError):
        InventoryLowStockIngredient(**data)


@pytest.mark.parametrize("field,value", [
    ("name", 5), ("name", "x" * 151), ("unit", ""), ("unit", " "),
    ("unit", "\t\n"), ("unit", "x" * 51), ("unit", 5), ("is_active", 1), ("is_active", "true"),
])
def test_strict_projection_text_and_active_flag(field, value):
    data = ingredient()
    data[field] = value
    with pytest.raises(ValidationError):
        InventoryLowStockIngredient(**data)


@pytest.mark.parametrize("value", [Decimal("-1"), Decimal("0.00001"), Decimal("100000000"),
    Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), 1.0, True, "1", None])
@pytest.mark.parametrize("field", ["quantity_on_hand", "threshold_quantity"])
def test_saved_quantities_reject_coercion_and_invalid_bounds(field, value):
    data = item()
    data[field] = value
    with pytest.raises(ValidationError):
        InventoryLowStockItem(**data)


@pytest.mark.parametrize("value", [Decimal("-0.00000"), Decimal("99999999.999900")])
def test_exact_bounds_and_canonical_wire_quantities(value):
    data = item()
    data.update(quantity_on_hand=value, threshold_quantity=value)
    result = InventoryLowStockRead(restaurant_id=1, calculation_basis="saved_stock_and_configured_thresholds", ingredients=[data])
    wire = json.loads(result.model_dump_json())
    assert isinstance(result.ingredients, tuple)
    assert isinstance(wire["ingredients"], list)
    expected = "0.0000" if value == 0 else "99999999.9999"
    assert wire["ingredients"][0]["quantity_on_hand"] == expected
    assert wire["ingredients"][0]["threshold_quantity"] == expected
    assert wire["ingredients"][0]["stock_updated_at"] == "2026-01-15T00:00:00Z"
    with pytest.raises(ValidationError):
        result.ingredients[0].status = "inactive"


@pytest.mark.parametrize("value", [datetime(2026, 1, 15), "2026-01-15T00:00:00", 123, 123.0, True, "123", None])
def test_balance_requires_explicit_aware_timestamp(value):
    with pytest.raises(ValidationError):
        InventoryLowStockBalance(id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("1"), updated_at=value)


def test_timestamp_utc_normalization_and_exact_unit_preservation():
    data = item()
    data.update(unit=" GrÁms ", threshold_unit=" GrÁms ", stock_updated_at="2026-01-14T16:00:00-08:00")
    result = InventoryLowStockItem(**data)
    assert result.unit == result.threshold_unit == " GrÁms "
    assert result.stock_updated_at == STAMP


@pytest.mark.parametrize("changes", [
    {"quantity_on_hand": None}, {"stock_updated_at": None}, {"threshold_quantity": None},
    {"threshold_unit": None}, {"threshold_unit": "Grams"}, {"status": "above_threshold"},
    {"is_active": False}, {"status": "unknown_stock"}, {"status": "unconfigured"},
])
def test_output_rejects_inconsistent_pairs_units_and_priority(changes):
    data = item()
    data.update(changes)
    with pytest.raises(ValidationError):
        InventoryLowStockItem(**data)


@pytest.mark.parametrize("field", ["restaurant_id", "ingredient_id", "threshold_quantity", "unit"])
def test_partial_threshold_is_invalid(field):
    data = dict(restaurant_id=1, ingredient_id=1, threshold_quantity=Decimal("0"), unit="grams")
    del data[field]
    with pytest.raises(ValidationError):
        InventoryLowStockThreshold(**data)


def test_output_rejects_duplicates_unsorted_results_and_bypassed_nested_models():
    first = InventoryLowStockItem(**item())
    second = first.model_copy(update={"ingredient_id": 2})
    for rows in [(first, first), (second, first), (first.model_copy(update={"status": "inactive"}),)]:
        with pytest.raises(ValidationError):
            InventoryLowStockRead(restaurant_id=1, calculation_basis="saved_stock_and_configured_thresholds", ingredients=rows)


def test_restrictive_decimal_context_does_not_change_validation_or_serialization():
    data = item()
    data.update(quantity_on_hand=Decimal("99999999.999900"), threshold_quantity=Decimal("99999999.9999"))
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy(), context.traps.copy())
        assert InventoryLowStockItem(**data).model_dump(mode="json")["quantity_on_hand"] == "99999999.9999"
        assert (context.prec, context.flags, context.traps) == before


@pytest.mark.parametrize("field", list(item()))
def test_output_facts_are_required_even_when_nullable(field):
    data = item()
    del data[field]
    with pytest.raises(ValidationError):
        InventoryLowStockItem(**data)


def test_serialization_schema_keeps_required_nullable_facts_and_json_array():
    schema = InventoryLowStockRead.model_json_schema(mode="serialization")
    assert schema["additionalProperties"] is False
    assert schema["properties"]["ingredients"]["type"] == "array"
    assert set(schema["required"]) == {"restaurant_id", "calculation_basis", "ingredients"}
    row = schema["$defs"]["InventoryLowStockItem"]
    assert set(row["required"]) == set(item())
    for field in ["quantity_on_hand", "threshold_quantity"]:
        assert {part["type"] for part in row["properties"][field]["anyOf"]} == {"string", "null"}
    result = InventoryLowStockRead(restaurant_id=1, calculation_basis="saved_stock_and_configured_thresholds", ingredients=[item()])
    assert InventoryLowStockRead.model_validate_json(result.model_dump_json()) == result
