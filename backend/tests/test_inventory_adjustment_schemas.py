"""Adjustment request boundaries; no database or engine is involved."""

from decimal import Decimal, Inexact, localcontext
import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import InventoryAdjustmentRequest


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")


@pytest.fixture
def payload():
    return {
        "ingredient_id": 1,
        "idempotency_key": KEY,
        "quantity_delta": Decimal("1250.25"),
        "unit": "grams",
        "reason": "Reviewed stock correction",
    }


def test_adjustment_preserves_signed_delta_and_round_trips(payload):
    request = InventoryAdjustmentRequest(**payload)
    assert request.model_dump(mode="json") == {
        **payload, "idempotency_key": str(KEY), "quantity_delta": "1250.2500",
    }
    assert InventoryAdjustmentRequest.model_validate_json(request.model_dump_json()) == request
    assert payload["quantity_delta"] == Decimal("1250.25")


@pytest.mark.parametrize("value,expected", [
    ("0.0001", "0.0001"), ("-0.0001", "-0.0001"),
    ("1", "1.0000"), ("-1", "-1.0000"),
    ("99999999.9999", "99999999.9999"),
    ("-99999999.9999", "-99999999.9999"),
    (Decimal("1.250000"), "1.2500"), (Decimal("-1.250000"), "-1.2500"),
    (Decimal("1E+3"), "1000.0000"), (Decimal("-1E+3"), "-1000.0000"),
])
def test_signed_exact_delta_boundaries(payload, value, expected):
    request = InventoryAdjustmentRequest(**{**payload, "quantity_delta": value})
    assert request.model_dump(mode="json")["quantity_delta"] == expected
    assert InventoryAdjustmentRequest.model_validate_json(request.model_dump_json()) == request


@pytest.mark.parametrize("value", [
    None, True, False, 0, 1, -1, 1.25, -1.25,
    Decimal("0"), Decimal("-0"), Decimal("-0.0000"),
    Decimal("100000000"), Decimal("-100000000"),
    Decimal("0.00001"), Decimal("-0.00001"),
    Decimal("1.00001"), Decimal("-1.00001"),
    Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity"),
    "0", "0.0000", "-0", "-0.0000",
    "100000000", "-100000000", "0.00001", "-0.00001", "1.00000", "-1.00000",
    "NaN", "Infinity", "", " 1", "1 ", " -1", "-1 ", "+1", "+0.1",
    "01", "-01", "1e3", "-1e3", "1,000", "١", "−1", "--1", ".1", "-.1", "1.", [], {},
])
def test_invalid_delta_rejected_without_coercion_or_rounding(payload, value):
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest(**{**payload, "quantity_delta": value})


@pytest.mark.parametrize("number", [0, 1, -1, 1.25, -1.25, 99999999.9999, -99999999.9999])
def test_json_numbers_are_not_exact_quantity_strings(payload, number):
    wire = InventoryAdjustmentRequest(**payload).model_dump(mode="json")
    wire["quantity_delta"] = number
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_identifier_rejects_invalid_or_coerced_values(payload, value):
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest(**{**payload, "ingredient_id": value})


def test_identifier_accepts_largest_database_integer(payload):
    request = InventoryAdjustmentRequest(**{**payload, "ingredient_id": 2147483647})
    assert request.ingredient_id == 2147483647


@pytest.mark.parametrize("field", [
    "ingredient_id", "idempotency_key", "quantity_delta", "unit", "reason",
])
def test_all_fields_are_required(payload, field):
    del payload[field]
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest(**payload)


@pytest.mark.parametrize("field", [
    "restaurant_id", "recorded_by_user_id", "role", "authorized", "force",
    "create_missing", "quantity_on_hand", "quantity", "kind",
    "order_id", "supplier_id", "expense_id", "created_at", "items",
])
def test_identity_stock_overrides_and_out_of_scope_fields_are_rejected(payload, field):
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest(**{**payload, field: 1})


@pytest.mark.parametrize("field,limit", [("unit", 50), ("reason", 500)])
def test_text_is_strict_nonblank_bounded_and_preserved(payload, field, limit):
    for value in ["", " \t\n", None, True, 123, b"grams", "x" * (limit + 1)]:
        with pytest.raises(ValidationError):
            InventoryAdjustmentRequest(**{**payload, field: value})
    for value in [" x ", "x" * limit]:
        request = InventoryAdjustmentRequest(**{**payload, field: value})
        assert getattr(request, field) == value


@pytest.mark.parametrize("value", [
    None, True, 1, "invalid", KEY.bytes, KEY.hex, "{" + str(KEY) + "}",
])
def test_key_requires_explicit_uuid(payload, value):
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest(**{**payload, "idempotency_key": value})


def test_uuid_normalizes_and_request_is_frozen(payload):
    request = InventoryAdjustmentRequest(**{
        **payload, "idempotency_key": str(KEY).upper(),
    })
    assert request.idempotency_key == KEY
    with pytest.raises(ValidationError):
        request.quantity_delta = Decimal("2")
    with pytest.raises(ValidationError):
        request.reason = "changed"


@pytest.mark.parametrize("precision", [6, 28, 50])
@pytest.mark.parametrize("text", ["99999999.999900", "-99999999.999900"])
def test_decimal_context_does_not_round_or_change_validation(payload, precision, text):
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy(), context.traps.copy())
        request = InventoryAdjustmentRequest(**{
            **payload, "quantity_delta": Decimal(text),
        })
        assert request.model_dump(mode="json")["quantity_delta"] == text[:-2]
        assert (context.prec, context.flags, context.traps) == before
