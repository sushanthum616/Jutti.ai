"""Reversal request boundaries; no database or engine is involved."""

from decimal import Decimal
import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import InventoryReversalRequest


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")


@pytest.fixture
def payload():
    return {
        "original_operation_id": 1,
        "idempotency_key": KEY,
        "reason": "Reviewed physical stock and confirmed correction",
    }


def test_original_operation_and_reason_are_preserved_and_round_trip(payload):
    request = InventoryReversalRequest(**payload)
    assert request.model_dump(mode="json") == {
        **payload, "idempotency_key": str(KEY),
    }
    assert InventoryReversalRequest.model_validate_json(request.model_dump_json()) == request
    assert set(request.model_dump()) == {"original_operation_id", "idempotency_key", "reason"}


@pytest.mark.parametrize("value", [1, 2147483647])
def test_operation_identifier_accepts_database_bounds(payload, value):
    assert InventoryReversalRequest(**{
        **payload, "original_operation_id": value,
    }).original_operation_id == value


@pytest.mark.parametrize("value", [
    0, -1, 2147483648, True, False, 1.0, "1", Decimal("1"), None, [], {},
])
def test_operation_identifier_rejects_invalid_or_coerced_values(payload, value):
    with pytest.raises(ValidationError):
        InventoryReversalRequest(**{**payload, "original_operation_id": value})


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_json_operation_identifier_is_strict(payload, value):
    wire = InventoryReversalRequest(**payload).model_dump(mode="json")
    wire["original_operation_id"] = value
    with pytest.raises(ValidationError):
        InventoryReversalRequest.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("field", ["original_operation_id", "idempotency_key", "reason"])
def test_all_fields_are_required(payload, field):
    del payload[field]
    with pytest.raises(ValidationError):
        InventoryReversalRequest(**payload)


@pytest.mark.parametrize("field", [
    "restaurant_id", "recorded_by_user_id", "role", "authorized", "force",
    "create_missing", "ingredient_id", "quantity", "quantity_delta", "quantity_on_hand",
    "unit", "kind", "order_id", "reverses_operation_id", "operation_id",
    "movement_id", "items", "partial", "created_at", "supplier_id", "expense_id",
])
def test_mutation_overrides_identity_and_partial_reversals_are_rejected(payload, field):
    with pytest.raises(ValidationError):
        InventoryReversalRequest(**{**payload, field: 1})


@pytest.mark.parametrize("value", ["", " \t\n", None, True, 123, b"reviewed", "x" * 501])
def test_reason_is_strict_nonblank_and_bounded(payload, value):
    with pytest.raises(ValidationError):
        InventoryReversalRequest(**{**payload, "reason": value})


@pytest.mark.parametrize("value", [" x ", "x" * 500, "Correction — reviewed physical stock"])
def test_reason_is_preserved_exactly(payload, value):
    assert InventoryReversalRequest(**{**payload, "reason": value}).reason == value


@pytest.mark.parametrize("value", [
    None, True, 1, "invalid", KEY.bytes, KEY.hex, "{" + str(KEY) + "}", " " + str(KEY),
])
def test_retry_key_requires_explicit_uuid(payload, value):
    with pytest.raises(ValidationError):
        InventoryReversalRequest(**{**payload, "idempotency_key": value})


def test_uuid_text_normalizes(payload):
    request = InventoryReversalRequest(**{**payload, "idempotency_key": str(KEY).upper()})
    assert request.idempotency_key == KEY
    assert request.model_dump(mode="json")["idempotency_key"] == str(KEY)


@pytest.mark.parametrize("field,value", [
    ("original_operation_id", 2), ("idempotency_key", UUID(int=1)), ("reason", "changed"),
])
def test_request_fields_are_frozen(payload, field, value):
    request = InventoryReversalRequest(**payload)
    with pytest.raises(ValidationError):
        setattr(request, field, value)
