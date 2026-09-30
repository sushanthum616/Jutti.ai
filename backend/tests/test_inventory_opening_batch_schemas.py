"""Batch boundary checks only; no engine, service execution or database access."""

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import InventoryOpeningBatchRequest, InventoryOpeningRequest
from app.schemas.inventory_opening import MAX_OPENING_BATCH_ITEMS
from app.services.inventory_opening import opening_request_fingerprint


def item(number=1):
    return dict(
        ingredient_id=number, idempotency_key=UUID(int=number),
        expected_quantity_on_hand=Decimal("1.2500"), expected_unit="grams",
        expected_updated_at=datetime(2026, 1, 15, tzinfo=timezone.utc),
        reason="Reviewed synthetic batch opening",
    )


@pytest.mark.parametrize("count", [1, MAX_OPENING_BATCH_ITEMS])
def test_accepts_bounded_inputs_and_preserves_order(count):
    inputs = [item(number) for number in reversed(range(1, count + 1))]
    before = deepcopy(inputs)
    result = InventoryOpeningBatchRequest(items=inputs)
    assert isinstance(result.items, tuple)
    assert [value.ingredient_id for value in result.items] == [value["ingredient_id"] for value in inputs]
    assert inputs == before


@pytest.mark.parametrize("value", [[], (), None, {}, "items", 1, True])
def test_invalid_collection_rejected(value):
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=value)


def test_over_limit_and_omitted_items_rejected():
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=[item(i) for i in range(1, 102)])
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest()


@pytest.mark.parametrize("same_key", [True, False])
def test_duplicate_ingredient_rejected(same_key):
    second = {**item(2), "ingredient_id": 1}
    if same_key:
        second["idempotency_key"] = item(1)["idempotency_key"]
    with pytest.raises(ValidationError, match="ingredient"):
        InventoryOpeningBatchRequest(items=[item(), second])


@pytest.mark.parametrize("representation", ["object", "text", "uppercase"])
def test_duplicate_normalized_key_rejected(representation):
    first = item()
    first["idempotency_key"] = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")
    key = first["idempotency_key"]
    if representation == "text":
        key = str(key)
    elif representation == "uppercase":
        key = str(key).upper()
    with pytest.raises(ValidationError, match="distinct idempotency key"):
        InventoryOpeningBatchRequest(items=[first, {**item(2), "idempotency_key": key}])


@pytest.mark.parametrize("field,value", [
    ("ingredient_id", True), ("ingredient_id", "1"),
    ("expected_quantity_on_hand", Decimal("-1")),
    ("expected_quantity_on_hand", Decimal("0.00001")),
    ("expected_quantity_on_hand", Decimal("NaN")),
    ("expected_quantity_on_hand", 1.25),
    ("expected_unit", " "), ("expected_updated_at", datetime(2026, 1, 15)),
    ("reason", ""), ("idempotency_key", "bad"),
])
def test_one_invalid_item_rejects_whole_batch(field, value):
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=[item(), {**item(2), field: value}])


@pytest.mark.parametrize("field", list(item().keys()))
def test_nested_review_fields_are_required(field):
    second = item(2)
    del second[field]
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=[item(), second])


@pytest.mark.parametrize("field", ["restaurant_id", "recorded_by_user_id", "force", "authorized", "batch_id"])
def test_top_level_extra_fields_rejected(field):
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=[item()], **{field: 1})


def test_nested_identity_and_mutation_fields_rejected():
    for field in ["recorded_by_user_id", "quantity_delta", "create_missing"]:
        with pytest.raises(ValidationError):
            InventoryOpeningBatchRequest(items=[{**item(), field: 1}])


@pytest.mark.parametrize("method", ["construct", "copy"])
def test_bypassed_nested_models_are_revalidated(method):
    bad = (
        InventoryOpeningRequest.model_construct(**{**item(2), "expected_quantity_on_hand": Decimal("-1")})
        if method == "construct" else InventoryOpeningRequest(**item(2)).model_copy(
            update={"expected_quantity_on_hand": Decimal("-1")}
        )
    )
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=[InventoryOpeningRequest(**item()), bad])


def test_nested_construct_with_missing_field_rejected():
    values = item()
    del values["expected_updated_at"]
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest(items=[InventoryOpeningRequest.model_construct(**values)])


def test_batch_is_detached_from_mutable_caller_input():
    data = [item(), item(2)]
    result = InventoryOpeningBatchRequest(items=data)
    data[0]["reason"] = "Changed"
    data.clear()
    assert len(result.items) == 2
    assert result.items[0].reason == "Reviewed synthetic batch opening"
    with pytest.raises(ValidationError):
        result.items = ()
    with pytest.raises(ValidationError):
        result.items[0].reason = "Changed"


def test_json_round_trip_uses_exact_decimal_strings_and_uuid_text():
    result = InventoryOpeningBatchRequest(items=[item(), item(2)])
    wire = json.loads(result.model_dump_json())
    assert wire["items"][0]["expected_quantity_on_hand"] == "1.2500"
    assert wire["items"][0]["idempotency_key"] == str(UUID(int=1))
    assert InventoryOpeningBatchRequest.model_validate_json(result.model_dump_json()) == result
    wire["items"][1]["expected_quantity_on_hand"] = 1.25
    with pytest.raises(ValidationError):
        InventoryOpeningBatchRequest.model_validate_json(json.dumps(wire))


def test_single_item_fingerprints_are_unchanged_by_batch_membership_or_order():
    first = InventoryOpeningRequest(**item())
    second = InventoryOpeningRequest(**item(2))
    for inputs in [(first,), (first, second), (second, first)]:
        batch = InventoryOpeningBatchRequest(items=inputs)
        member = next(value for value in batch.items if value.ingredient_id == first.ingredient_id)
        assert opening_request_fingerprint(1, 2, member) == opening_request_fingerprint(1, 2, first)
