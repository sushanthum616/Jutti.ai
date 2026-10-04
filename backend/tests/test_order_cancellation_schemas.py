"""Cancellation representation boundaries; no database access is required."""

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import OrderCancellationRequest, OrderCancellationResult


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")
RESULT_IDS = ("cancellation_id", "restaurant_id", "order_id", "cancelled_by_user_id")


@pytest.fixture
def request_data():
    return {"order_id": 1, "idempotency_key": KEY, "reason": " Reviewed cancellation "}


@pytest.fixture
def result_data():
    return {
        "cancellation_id": 3,
        "restaurant_id": 1,
        "order_id": 2,
        "cancelled_by_user_id": 4,
        "cancellation_reason": " Reviewed cancellation ",
        "cancelled_at": "2026-01-15T10:00:01-08:00",
        "status": "cancelled",
    }


def test_public_exports():
    import app.schemas as schemas
    from app.schemas.order_cancellation import (
        OrderCancellationRequest as Request, OrderCancellationResult as Result,
    )

    assert schemas.OrderCancellationRequest is Request
    assert schemas.OrderCancellationResult is Result
    assert {"OrderCancellationRequest", "OrderCancellationResult"} <= set(schemas.__all__)


@pytest.mark.parametrize("value", [KEY, str(KEY), str(KEY).upper()])
def test_request_explicit_uuid_and_exact_reason(request_data, value):
    source = {**request_data, "idempotency_key": value}
    original = deepcopy(source)
    request = OrderCancellationRequest.model_validate(source)
    assert source == original
    assert request.idempotency_key == KEY
    assert request.reason == source["reason"]
    assert set(request.model_dump()) == {"order_id", "idempotency_key", "reason"}
    assert request.model_dump(mode="json")["idempotency_key"] == str(KEY)
    assert OrderCancellationRequest.model_validate_json(request.model_dump_json()) == request


@pytest.mark.parametrize("value", [
    None, True, 1, "bad", KEY.bytes, KEY.hex, "{" + str(KEY) + "}",
    "urn:uuid:" + str(KEY), " " + str(KEY), str(KEY) + " ",
])
def test_request_uuid_rejects_implicit_representations(request_data, value):
    with pytest.raises(ValidationError):
        OrderCancellationRequest(**{**request_data, "idempotency_key": value})


@pytest.mark.parametrize("value", [1, 2147483647])
def test_identifier_boundaries(request_data, result_data, value):
    assert OrderCancellationRequest(**{**request_data, "order_id": value}).order_id == value
    result = OrderCancellationResult(**{**result_data, **dict.fromkeys(RESULT_IDS, value)})
    assert all(getattr(result, field) == value for field in RESULT_IDS)


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, False, 1.0, "1", Decimal("1"), None])
def test_identifier_rejects_invalid_and_coerced_values(request_data, result_data, value):
    with pytest.raises(ValidationError):
        OrderCancellationRequest(**{**request_data, "order_id": value})
    for field in RESULT_IDS:
        with pytest.raises(ValidationError):
            OrderCancellationResult(**{**result_data, field: value})


@pytest.mark.parametrize("value", [True, 1.0, "1", None])
def test_json_identifiers_remain_strict(request_data, result_data, value):
    request_wire = {**request_data, "idempotency_key": str(KEY), "order_id": value}
    with pytest.raises(ValidationError):
        OrderCancellationRequest.model_validate_json(json.dumps(request_wire))
    for field in RESULT_IDS:
        with pytest.raises(ValidationError):
            OrderCancellationResult.model_validate_json(json.dumps({**result_data, field: value}))


@pytest.mark.parametrize("value", ["", " \t\n", "\u2003", None, True, 1, b"reason", "x" * 501])
def test_reason_boundaries_are_strict(request_data, result_data, value):
    with pytest.raises(ValidationError):
        OrderCancellationRequest(**{**request_data, "reason": value})
    with pytest.raises(ValidationError):
        OrderCancellationResult(**{**result_data, "cancellation_reason": value})


@pytest.mark.parametrize("value", ["x", "x" * 500, " \tCafe\u0301 cancelled\n "])
def test_reason_preserves_exact_text(request_data, result_data, value):
    request = OrderCancellationRequest(**{**request_data, "reason": value})
    result = OrderCancellationResult(**{**result_data, "cancellation_reason": value})
    assert request.reason == result.cancellation_reason == value
    assert OrderCancellationRequest.model_validate_json(request.model_dump_json()) == request
    assert OrderCancellationResult.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("field", ["order_id", "idempotency_key", "reason"])
def test_request_fields_required(request_data, field):
    del request_data[field]
    with pytest.raises(ValidationError):
        OrderCancellationRequest(**request_data)


@pytest.mark.parametrize("field", [
    "restaurant_id", "cancelled_by_user_id", "recorded_by_user_id", "role", "authorized",
    "force", "status", "items", "movements", "quantity", "quantity_delta", "price",
    "reversal_of_operation_id", "restore_stock", "cancelled_at", "completed_at", "created_at",
])
def test_request_rejects_identity_mutation_reversal_and_time_overrides(request_data, field):
    with pytest.raises(ValidationError):
        OrderCancellationRequest(**{**request_data, field: 1})


@pytest.mark.parametrize("value", [
    "2026-01-15T10:00:01-08:00", "2026-01-15T23:30:01+05:30",
    "2026-01-15T18:00:01Z",
    datetime(2026, 1, 15, 10, 0, 1, tzinfo=timezone(timedelta(hours=-8))),
])
def test_result_normalizes_explicit_timestamps_to_utc(result_data, value):
    source = {**result_data, "cancelled_at": value}
    original = deepcopy(source)
    result = OrderCancellationResult.model_validate(source)
    assert source == original
    assert result.cancelled_at == datetime(2026, 1, 15, 18, 0, 1, tzinfo=timezone.utc)
    assert result.cancelled_at.tzinfo is timezone.utc
    assert result.model_dump(mode="json")["cancelled_at"] == "2026-01-15T18:00:01Z"
    assert result.cancellation_reason == source["cancellation_reason"]
    assert set(result.model_dump()) == set(source)
    assert OrderCancellationResult.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("value", [
    "2026-01-15", "2026-01-15T18:00:00", "2026-01-15 18:00:00Z",
    datetime(2026, 1, 15), date(2026, 1, 15), 1768492800, 1768492800.0,
    Decimal("1768492800"), "1768492800", True, None, b"2026-01-15T18:00:00Z", "badTtime",
])
def test_result_requires_explicit_aware_timestamp(result_data, value):
    with pytest.raises(ValidationError):
        OrderCancellationResult(**{**result_data, "cancelled_at": value})


@pytest.mark.parametrize("field", [*RESULT_IDS, "cancellation_reason", "cancelled_at", "status"])
def test_result_fields_required(result_data, field):
    del result_data[field]
    with pytest.raises(ValidationError):
        OrderCancellationResult(**result_data)


@pytest.mark.parametrize("value", ["open", "completed", "Cancelled", " cancelled ", True, None, b"cancelled"])
def test_result_requires_exact_cancelled_status(result_data, value):
    with pytest.raises(ValidationError):
        OrderCancellationResult(**{**result_data, "status": value})


@pytest.mark.parametrize("field", ["idempotency_key", "operation_id", "movements", "quantity_on_hand", "restored_quantity"])
def test_result_rejects_unrecorded_claims(result_data, field):
    with pytest.raises(ValidationError):
        OrderCancellationResult(**{**result_data, field: 1})


def test_models_are_frozen_and_revalidate_bypasses(request_data, result_data):
    request = OrderCancellationRequest(**request_data)
    result = OrderCancellationResult(**result_data)
    for model, field, value in [(request, "reason", "changed"), (result, "status", "open")]:
        with pytest.raises(ValidationError):
            setattr(model, field, value)

    for model, update in [
        (request, {"order_id": True}), (request, {"reason": " "}),
        (request, {"idempotency_key": KEY.hex}),
        (result, {"cancelled_by_user_id": True}), (result, {"cancellation_reason": " "}),
        (result, {"cancelled_at": datetime(2026, 1, 15)}), (result, {"status": "open"}),
    ]:
        with pytest.raises(ValidationError):
            type(model).model_validate(model.model_copy(update=update))

    for cls, source, update in [
        (OrderCancellationRequest, request_data, {"order_id": True}),
        (OrderCancellationResult, result_data, {"status": "open"}),
    ]:
        with pytest.raises(ValidationError):
            cls.model_validate(cls.model_construct(**{**source, **update}))
