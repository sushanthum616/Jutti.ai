from datetime import date, datetime, timezone
from decimal import Decimal, Inexact, localcontext
import json

import pytest
from pydantic import ValidationError

from app.schemas import (
    IngredientConsumptionItem, IngredientConsumptionQuery, IngredientConsumptionRead,
)
from app.services.ingredient_consumption import IngredientConsumption


@pytest.fixture
def payload():
    return {
        "restaurant_id": 1,
        "timezone": "America/Los_Angeles",
        "start_date": date(2026, 1, 15),
        "end_date": date(2026, 1, 15),
        "calculation_basis": "current_recipes",
        "ingredients": [
            {"ingredient_id": 1, "name": "Rice", "unit": "grams", "estimated_quantity": Decimal("400")}
        ],
    }


@pytest.mark.parametrize(("start", "end"), [
    ("2026-01-15", "2026-01-15"),
    ("2024-01-01", "2024-12-31"),
    ("2025-01-01", "2026-01-01"),
    ("2026-03-08", "2026-03-08"),
])
def test_query_reuses_inclusive_local_date_rules(start, end):
    result = IngredientConsumptionQuery(start_date=start, end_date=end)
    assert result.model_dump(mode="json") == {"start_date": start, "end_date": end}


@pytest.mark.parametrize(("start", "end"), [
    ("2026-01-16", "2026-01-15"),
    ("2024-01-01", "2025-01-01"),
    ("2025-01-01", "2026-01-02"),
])
def test_query_rejects_reversed_and_oversized_ranges(start, end):
    with pytest.raises(ValidationError):
        IngredientConsumptionQuery(start_date=start, end_date=end)


@pytest.mark.parametrize("value", [
    None, True, 1768435200, "20260115", "2026-1-15", "2026-02-29",
    "2026-01-15T00:00:00Z", " 2026-01-15", "0000-01-01",
    datetime(2026, 1, 15, tzinfo=timezone.utc), ["2026-01-15"],
])
@pytest.mark.parametrize("field", ["start_date", "end_date"])
def test_query_rejects_noncanonical_dates(field, value):
    values = {"start_date": "2026-01-15", "end_date": "2026-01-15", field: value}
    with pytest.raises(ValidationError):
        IngredientConsumptionQuery(**values)


@pytest.mark.parametrize("extra", ["period", "status", "timezone", "restaurant_id"])
def test_query_rejects_unsupported_parameters(extra):
    with pytest.raises(ValidationError):
        IngredientConsumptionQuery(start_date="2026-01-15", end_date="2026-01-15", **{extra: "x"})


def test_response_maps_calculator_output_without_mutation(payload):
    row = IngredientConsumption(1, "Rice", "grams", Decimal("400.0000"))
    payload["ingredients"] = [row]
    response = IngredientConsumptionRead(**payload)
    assert json.loads(response.model_dump_json()) == {
        "restaurant_id": 1, "timezone": "America/Los_Angeles",
        "start_date": "2026-01-15", "end_date": "2026-01-15",
        "calculation_basis": "current_recipes",
        "ingredients": [
            {"ingredient_id": 1, "name": "Rice", "unit": "grams", "estimated_quantity": "400.0000"}
        ],
    }
    assert payload["ingredients"] == [row]
    assert isinstance(response.ingredients[0].estimated_quantity, Decimal)
    assert IngredientConsumptionRead.model_validate_json(response.model_dump_json()) == response


def test_empty_estimate_requires_explicit_empty_list(payload):
    payload["ingredients"] = []
    assert IngredientConsumptionRead(**payload).ingredients == []


@pytest.mark.parametrize("field", [
    "restaurant_id", "timezone", "start_date", "end_date", "calculation_basis", "ingredients",
])
@pytest.mark.parametrize("null", [False, True])
def test_all_response_fields_are_required_and_nonnullable(payload, field, null):
    if null:
        payload[field] = None
    else:
        del payload[field]
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize("field", ["ingredient_id", "name", "unit", "estimated_quantity"])
@pytest.mark.parametrize("null", [False, True])
def test_all_item_fields_are_required_and_nonnullable(payload, field, null):
    if null:
        payload["ingredients"][0][field] = None
    else:
        del payload["ingredients"][0][field]
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1"])
@pytest.mark.parametrize("location", ["restaurant", "ingredient"])
def test_ids_are_strict_positive_postgresql_integers(payload, value, location):
    if location == "restaurant":
        payload["restaurant_id"] = value
    else:
        payload["ingredients"][0]["ingredient_id"] = value
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize(("value", "expected"), [
    ("0.0001", "0.0001"), ("1", "1.0000"), ("1.230000", "1.2300"),
    ("100000000.0000", "100000000.0000"),
    ("429496729399570503.2707", "429496729399570503.2707"),
])
def test_exact_decimal_serialization_allows_aggregates_above_column_limit(payload, value, expected):
    payload["ingredients"][0]["estimated_quantity"] = Decimal(value)
    result = IngredientConsumptionRead(**payload)
    assert result.model_dump(mode="json")["ingredients"][0]["estimated_quantity"] == expected


@pytest.mark.parametrize("value", [
    Decimal("0"), Decimal("-0.0000"), Decimal("-0.0001"), Decimal("0.00001"),
    Decimal("1.23456"), Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"),
    Decimal("-Infinity"), 1, 1.2, True, "400.0000",
])
def test_quantity_rejects_invalid_values_without_coercion_or_rounding(payload, value):
    payload["ingredients"][0]["estimated_quantity"] = value
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize(("field", "value"), [
    ("name", 123), ("name", "x" * 151),
    ("unit", ""), ("unit", "   "), ("unit", 123), ("unit", "x" * 51),
])
def test_item_text_boundaries(payload, field, value):
    payload["ingredients"][0][field] = value
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


def test_stored_text_is_not_trimmed_or_converted(payload):
    payload["ingredients"][0].update(name=" Rice ", unit=" grams ")
    item = IngredientConsumptionRead(**payload).ingredients[0]
    assert item.name == " Rice " and item.unit == " grams "


@pytest.mark.parametrize("value", ["", "Unknown/Zone", 123])
def test_timezone_must_be_recognized(payload, value):
    payload["timezone"] = value
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize("value", ["historical", "actual_consumption", "stock_deduction"])
def test_basis_cannot_claim_historical_or_stock_movement_results(payload, value):
    payload["calculation_basis"] = value
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


def test_duplicate_ingredients_rejected_instead_of_double_reporting(payload):
    payload["ingredients"].append(dict(payload["ingredients"][0]))
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize("extra", ["quantity_on_hand", "shortage", "cost", "waste"])
@pytest.mark.parametrize("location", ["response", "item"])
def test_stock_and_finance_fields_are_outside_the_contract(payload, extra, location):
    target = payload if location == "response" else payload["ingredients"][0]
    target[extra] = "0"
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


def test_response_also_enforces_date_range(payload):
    payload["end_date"] = date(2026, 1, 14)
    with pytest.raises(ValidationError):
        IngredientConsumptionRead(**payload)


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_quantity_validation_and_serialization_preserve_caller_context(payload, precision):
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.traps.copy(), context.flags.copy())
        payload["ingredients"][0]["estimated_quantity"] = Decimal("123456789012345678901234567890.123400")
        result = IngredientConsumptionRead(**payload)
        assert result.model_dump(mode="json")["ingredients"][0]["estimated_quantity"] == "123456789012345678901234567890.1234"
        payload["ingredients"][0]["estimated_quantity"] = Decimal("123456789012345678901234567890.12345")
        with pytest.raises(ValidationError):
            IngredientConsumptionRead(**payload)
        assert (context.prec, context.traps, context.flags) == before


def test_serialization_schema_documents_required_fields_and_string_quantities(payload):
    query = IngredientConsumptionQuery.model_json_schema()
    assert set(query["required"]) == {"start_date", "end_date"}
    assert query["additionalProperties"] is False
    response = IngredientConsumptionRead.model_json_schema(mode="serialization")
    assert set(response["required"]) == set(payload)
    assert response["additionalProperties"] is False
    assert response["properties"]["calculation_basis"]["const"] == "current_recipes"
    row = response["$defs"]["IngredientConsumptionItem"]
    assert set(row["required"]) == {"ingredient_id", "name", "unit", "estimated_quantity"}
    assert row["additionalProperties"] is False
    assert row["properties"]["estimated_quantity"]["type"] == "string"
    assert row["properties"]["ingredient_id"]["maximum"] == 2147483647
