"""Internal opening boundaries; no engine or database is involved."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, localcontext
import json
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.schemas import InventoryOpeningRequest
from app.services.inventory_opening import opening_request_fingerprint


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")
STAMP = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)


@pytest.fixture
def payload():
    return {
        "ingredient_id": 1,
        "idempotency_key": KEY,
        "expected_quantity_on_hand": Decimal("5000"),
        "expected_unit": "grams",
        "expected_updated_at": STAMP,
        "reason": "Reviewed saved stock",
    }


def test_reviewed_values_are_preserved_and_round_trip(payload):
    request = InventoryOpeningRequest(**payload)
    wire = request.model_dump(mode="json")
    assert wire == {
        **payload, "idempotency_key": str(KEY),
        "expected_quantity_on_hand": "5000.0000",
        "expected_updated_at": "2026-01-15T18:00:00Z",
    }
    assert InventoryOpeningRequest.model_validate_json(request.model_dump_json()) == request
    assert payload["expected_quantity_on_hand"] == Decimal("5000")


@pytest.mark.parametrize("value,expected", [
    ("0", "0.0000"), ("0.0001", "0.0001"), ("99999999.9999", "99999999.9999"),
    (Decimal("-0.0000"), "0.0000"), (Decimal("1.250000"), "1.2500"),
])
def test_exact_quantity_boundaries(payload, value, expected):
    payload["expected_quantity_on_hand"] = value
    assert InventoryOpeningRequest(**payload).model_dump(mode="json")["expected_quantity_on_hand"] == expected


@pytest.mark.parametrize("value", [
    None, True, False, 0, 1, 1.25, -1.25,
    Decimal("-1"), Decimal("100000000"), Decimal("0.00001"),
    Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity"),
    "-1", "100000000", "0.00001", "1.00000", "NaN", "Infinity", "",
    " 1", "1 ", "+1", "01", "1e3", "1,000", "١", [], {},
])
def test_invalid_quantity_is_rejected_without_rounding(payload, value):
    payload["expected_quantity_on_hand"] = value
    with pytest.raises(ValidationError):
        InventoryOpeningRequest(**payload)


@pytest.mark.parametrize("number", [0, 1, 1.25, 99999999.9999])
def test_json_numeric_tokens_are_rejected(payload, number):
    wire = InventoryOpeningRequest(**payload).model_dump(mode="json")
    wire["expected_quantity_on_hand"] = number
    with pytest.raises(ValidationError):
        InventoryOpeningRequest.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_ingredient_identifier_is_strict(payload, value):
    payload["ingredient_id"] = value
    with pytest.raises(ValidationError):
        InventoryOpeningRequest(**payload)


@pytest.mark.parametrize("field", [
    "ingredient_id", "idempotency_key", "expected_quantity_on_hand",
    "expected_unit", "expected_updated_at", "reason",
])
def test_all_review_fields_are_required(payload, field):
    del payload[field]
    with pytest.raises(ValidationError):
        InventoryOpeningRequest(**payload)


@pytest.mark.parametrize("field", [
    "restaurant_id", "recorded_by_user_id", "role", "authorized",
    "quantity_on_hand", "quantity_delta", "kind", "create_missing", "force",
])
def test_extra_mutation_or_identity_fields_are_rejected(payload, field):
    payload[field] = 1
    with pytest.raises(ValidationError):
        InventoryOpeningRequest(**payload)


@pytest.mark.parametrize("field,limit", [("expected_unit", 50), ("reason", 500)])
def test_text_is_required_bounded_and_preserved(payload, field, limit):
    for value in ["", " \t\n", None, True, 123, "x" * (limit + 1)]:
        with pytest.raises(ValidationError):
            InventoryOpeningRequest(**{**payload, field: value})
    value = " x "
    assert getattr(InventoryOpeningRequest(**{**payload, field: value}), field) == value
    assert getattr(InventoryOpeningRequest(**{**payload, field: "x" * limit}), field) == "x" * limit


@pytest.mark.parametrize("value", [None, 1, True, b"2026-01-15T18:00:00Z",
                                 "1768500000", "2026-01-15", "2026-01-15T18:00:00",
                                 datetime(2026, 1, 15), "bad"])
def test_timestamp_requires_explicit_timezone(payload, value):
    payload["expected_updated_at"] = value
    with pytest.raises(ValidationError):
        InventoryOpeningRequest(**payload)


def test_timezone_equivalence_normalizes_to_utc(payload):
    payload["expected_updated_at"] = "2026-01-15T10:00:00-08:00"
    assert InventoryOpeningRequest(**payload).expected_updated_at == STAMP


@pytest.mark.parametrize("value", [None, True, 1, "invalid", KEY.bytes, KEY.hex, "{" + str(KEY) + "}"])
def test_key_requires_explicit_uuid(payload, value):
    payload["idempotency_key"] = value
    with pytest.raises(ValidationError):
        InventoryOpeningRequest(**payload)


def test_uuid_text_normalizes_and_fields_are_frozen(payload):
    payload["idempotency_key"] = str(KEY).upper()
    request = InventoryOpeningRequest(**payload)
    assert request.idempotency_key == KEY
    with pytest.raises(ValidationError):
        request.reason = "changed"


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_validation_serialization_and_hash_do_not_depend_on_decimal_context(payload, precision):
    payload["expected_quantity_on_hand"] = Decimal("99999999.999900")
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy(), context.traps.copy())
        request = InventoryOpeningRequest(**payload)
        assert request.model_dump(mode="json")["expected_quantity_on_hand"] == "99999999.9999"
        assert len(opening_request_fingerprint(1, 2, request)) == 64
        assert (context.prec, context.flags, context.traps) == before


def test_fingerprint_canonicalizes_equivalent_representations(payload):
    first = InventoryOpeningRequest(**payload)
    second = InventoryOpeningRequest(**{
        **payload, "expected_quantity_on_hand": "5000.0000",
        "expected_updated_at": STAMP.astimezone(timezone(timedelta(hours=-8))),
        "idempotency_key": str(KEY).upper(),
    })
    assert opening_request_fingerprint(1, 2, first) == opening_request_fingerprint(1, 2, second)
    zero = InventoryOpeningRequest(**{**payload, "expected_quantity_on_hand": Decimal("-0")})
    assert opening_request_fingerprint(1, 2, zero) == opening_request_fingerprint(
        1, 2, InventoryOpeningRequest(**{**payload, "expected_quantity_on_hand": "0"}),
    )


@pytest.mark.parametrize("field,value", [
    ("ingredient_id", 2), ("expected_quantity_on_hand", Decimal("5000.0001")),
    ("expected_unit", "kilograms"), ("reason", "Different reviewed reason"),
    ("reason", "Reviewed saved stock "),
    ("expected_updated_at", STAMP + timedelta(microseconds=1)),
])
def test_fingerprint_changes_for_changed_review_inputs(payload, field, value):
    before = opening_request_fingerprint(1, 2, InventoryOpeningRequest(**payload))
    after = opening_request_fingerprint(1, 2, InventoryOpeningRequest(**{**payload, field: value}))
    assert before != after


def test_fingerprint_binds_restaurant_and_actor_but_not_retry_key(payload):
    request = InventoryOpeningRequest(**payload)
    baseline = opening_request_fingerprint(1, 2, request)
    assert baseline != opening_request_fingerprint(2, 2, request)
    assert baseline != opening_request_fingerprint(1, 3, request)
    assert baseline == opening_request_fingerprint(
        1, 2, InventoryOpeningRequest(**{**payload, "idempotency_key": uuid4()}),
    )
    assert len(baseline) == 64 and all(c in "0123456789abcdef" for c in baseline)


@pytest.mark.parametrize("field", ["restaurant", "actor"])
@pytest.mark.parametrize("value", [True, "1", 1.0, 0, -1, 2147483648, None])
def test_fingerprint_context_ids_are_strict(payload, field, value):
    request = InventoryOpeningRequest(**payload)
    with pytest.raises(ValidationError):
        opening_request_fingerprint(value if field == "restaurant" else 1,
                                    value if field == "actor" else 2, request)


@pytest.mark.parametrize("invalid", [Decimal("-1"), Decimal("NaN"), 1.25])
def test_fingerprint_revalidates_bypassed_request(payload, invalid):
    request = InventoryOpeningRequest(**payload).model_copy(
        update={"expected_quantity_on_hand": invalid},
    )
    with pytest.raises(ValidationError):
        opening_request_fingerprint(1, 2, request)
