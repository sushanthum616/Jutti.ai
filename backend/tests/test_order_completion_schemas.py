"""Completion representation boundaries; no database access is required."""

from datetime import datetime, timezone
from decimal import Decimal, localcontext
import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import OrderCompletionMovement, OrderCompletionRequest, OrderCompletionResult


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")


@pytest.fixture
def request_data():
    return {"order_id": 1, "idempotency_key": KEY, "reason": " Reviewed completion "}


@pytest.fixture
def movement_data():
    return {"movement_id": 3, "ingredient_id": 2, "quantity_delta": "-400.0000", "unit": "grams"}


@pytest.fixture
def result_data(movement_data):
    return {
        "restaurant_id": 1, "order_id": 1, "operation_id": 2,
        "created_at": "2026-01-15T10:00:00-08:00",
        "completed_at": "2026-01-15T18:00:01Z",
        "movements": [movement_data],
    }


def test_request_preserves_reason_and_normalizes_uuid(request_data):
    request_data["idempotency_key"] = str(KEY).upper()
    request = OrderCompletionRequest(**request_data)
    assert request.idempotency_key == KEY
    assert request.reason == " Reviewed completion "
    assert set(request.model_dump()) == {"order_id", "idempotency_key", "reason"}
    assert OrderCompletionRequest.model_validate_json(request.model_dump_json()) == request


@pytest.mark.parametrize("value", [1, 2147483647])
def test_request_id_bounds(request_data, value):
    assert OrderCompletionRequest(**{**request_data, "order_id": value}).order_id == value


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, False, 1.0, "1", Decimal("1"), None])
def test_request_id_rejects_coercion(request_data, value):
    with pytest.raises(ValidationError):
        OrderCompletionRequest(**{**request_data, "order_id": value})


@pytest.mark.parametrize("value", [0, True, 1.0, "1", None])
def test_json_request_id_is_strict(request_data, value):
    wire = {**request_data, "idempotency_key": str(KEY), "order_id": value}
    with pytest.raises(ValidationError):
        OrderCompletionRequest.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("field", ["order_id", "idempotency_key", "reason"])
def test_request_fields_required(request_data, field):
    del request_data[field]
    with pytest.raises(ValidationError):
        OrderCompletionRequest(**request_data)


@pytest.mark.parametrize("field", [
    "restaurant_id", "recorded_by_user_id", "role", "authorized", "force",
    "items", "movements", "quantity", "quantity_delta", "quantity_on_hand",
    "price", "status", "completed_at", "created_at", "recipe_id", "unit",
])
def test_request_rejects_identity_and_mutation_overrides(request_data, field):
    with pytest.raises(ValidationError):
        OrderCompletionRequest(**{**request_data, field: 1})


@pytest.mark.parametrize("value", [None, True, 1, "bad", KEY.bytes, KEY.hex, "{"+str(KEY)+"}", " "+str(KEY)])
def test_request_retry_key_is_explicit(request_data, value):
    with pytest.raises(ValidationError):
        OrderCompletionRequest(**{**request_data, "idempotency_key": value})


@pytest.mark.parametrize("value", ["", " \t\n", None, True, 1, b"reason", "x"*501])
def test_reason_rejects_invalid_values(request_data, value):
    with pytest.raises(ValidationError):
        OrderCompletionRequest(**{**request_data, "reason": value})


def test_reason_maximum_preserved(request_data):
    assert OrderCompletionRequest(**{**request_data, "reason": "x"*500}).reason == "x"*500


def test_request_is_frozen_and_copied_bypass_revalidates(request_data):
    request = OrderCompletionRequest(**request_data)
    with pytest.raises(ValidationError):
        request.order_id = 2
    invalid = request.model_copy(update={"order_id": True})
    with pytest.raises(ValidationError):
        OrderCompletionRequest.model_validate(invalid)


@pytest.mark.parametrize("value,expected", [
    ("-0.0001", "-0.0001"), ("-99999999.9999", "-99999999.9999"),
    (Decimal("-1.23000"), "-1.2300"), (Decimal("-1E-4"), "-0.0001"),
])
def test_negative_delta_exact_round_trip(movement_data, value, expected):
    with localcontext() as ctx:
        ctx.prec = 2
        row = OrderCompletionMovement(**{**movement_data, "quantity_delta": value})
        assert row.model_dump(mode="json")["quantity_delta"] == expected
        assert OrderCompletionMovement.model_validate_json(row.model_dump_json()) == row


@pytest.mark.parametrize("value", [
    "0", "-0.0000", Decimal("-0"), "1", Decimal("1"), "-100000000",
    "-0.00001", Decimal("-0.00001"), "NaN", Decimal("NaN"),
    Decimal("Infinity"), Decimal("-Infinity"), -1, -1.0, True, None,
    "-1e2", "+1", " -1", "-01", b"-1", "-1.00000",
])
def test_delta_rejects_nonnegative_inexact_and_coerced_values(movement_data, value):
    with pytest.raises(ValidationError):
        OrderCompletionMovement(**{**movement_data, "quantity_delta": value})


@pytest.mark.parametrize("field", ["movement_id", "ingredient_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_movement_ids_are_strict(movement_data, field, value):
    with pytest.raises(ValidationError):
        OrderCompletionMovement(**{**movement_data, field: value})


@pytest.mark.parametrize("value", ["", " \n", "x"*51, None, True, 1, b"grams"])
def test_unit_rejects_invalid_values(movement_data, value):
    with pytest.raises(ValidationError):
        OrderCompletionMovement(**{**movement_data, "unit": value})


def test_unit_text_is_preserved(movement_data):
    assert OrderCompletionMovement(**{**movement_data, "unit": " grams "}).unit == " grams "


def test_result_preserves_original_evidence_and_normalizes_time(result_data):
    result = OrderCompletionResult(**result_data)
    assert result.created_at == datetime(2026, 1, 15, 18, tzinfo=timezone.utc)
    assert result.completed_at == datetime(2026, 1, 15, 18, 0, 1, tzinfo=timezone.utc)
    assert isinstance(result.movements, tuple)
    assert result.movements[0].quantity_delta == Decimal("-400")
    assert OrderCompletionResult.model_validate_json(result.model_dump_json()) == result
    assert set(result.model_dump()) == {
        "restaurant_id", "order_id", "operation_id", "created_at", "completed_at", "movements",
    }
    with pytest.raises(ValidationError):
        result.order_id = 2
    with pytest.raises(ValidationError):
        result.movements[0].unit = "kg"


@pytest.mark.parametrize("field", ["restaurant_id", "order_id", "operation_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_result_ids_are_strict(result_data, field, value):
    with pytest.raises(ValidationError):
        OrderCompletionResult(**{**result_data, field: value})


@pytest.mark.parametrize("field", ["completed_at", "created_at"])
@pytest.mark.parametrize("value", [
    "2026-01-15", "2026-01-15T18:00:00", datetime(2026, 1, 15),
    1768492800, "1768492800", True, None, b"2026-01-15T18:00:00Z",
])
def test_result_timestamps_require_explicit_aware_values(result_data, field, value):
    with pytest.raises(ValidationError):
        OrderCompletionResult(**{**result_data, field: value})


@pytest.mark.parametrize("field", ["restaurant_id", "order_id", "operation_id", "created_at", "completed_at", "movements"])
def test_result_fields_required(result_data, field):
    del result_data[field]
    with pytest.raises(ValidationError):
        OrderCompletionResult(**result_data)


@pytest.mark.parametrize("value", [[], (), {}, None, "movements", iter([])])
def test_result_requires_nonempty_sequence(result_data, value):
    with pytest.raises(ValidationError):
        OrderCompletionResult(**{**result_data, "movements": value})


@pytest.mark.parametrize("other", [
    {"movement_id": 4, "ingredient_id": 2},
    {"movement_id": 3, "ingredient_id": 4},
    {"movement_id": 4, "ingredient_id": 1},
])
def test_result_rejects_duplicate_or_unordered_evidence(result_data, movement_data, other):
    result_data["movements"].append({**movement_data, **other})
    with pytest.raises(ValidationError):
        OrderCompletionResult(**result_data)


def test_result_accepts_sorted_distinct_ingredients(result_data, movement_data):
    result_data["movements"].append({**movement_data, "ingredient_id": 4, "movement_id": 1})
    result = OrderCompletionResult(**result_data)
    assert [m.ingredient_id for m in result.movements] == [2, 4]
    assert [m.movement_id for m in result.movements] == [3, 1]


@pytest.mark.parametrize("update", [{"quantity_delta": Decimal("0")}, {"ingredient_id": True}, {"unit": " "}])
def test_result_revalidates_nested_models(result_data, movement_data, update):
    result_data["movements"] = [OrderCompletionMovement(**movement_data).model_copy(update=update)]
    with pytest.raises(ValidationError):
        OrderCompletionResult(**result_data)


@pytest.mark.parametrize("field", ["quantity_on_hand", "role", "idempotency_key", "status"])
def test_result_rejects_unrecorded_claims(result_data, field):
    with pytest.raises(ValidationError):
        OrderCompletionResult(**{**result_data, field: 1})


def test_movement_rejects_extra_balance(movement_data):
    with pytest.raises(ValidationError):
        OrderCompletionMovement(**{**movement_data, "quantity_on_hand": "5000.0000"})


@pytest.mark.parametrize("field", ["movement_id", "ingredient_id", "quantity_delta", "unit"])
def test_movement_fields_required(movement_data, field):
    del movement_data[field]
    with pytest.raises(ValidationError):
        OrderCompletionMovement(**movement_data)
