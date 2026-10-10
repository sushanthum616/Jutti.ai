from datetime import datetime, timezone
import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.inventory_movement_history import (
    InventoryMovementHistoryItem, InventoryMovementHistoryRead, InventoryMovementHistorySummary,
)


@pytest.fixture
def summary():
    return dict(status="reconciled", quantity_on_hand=Decimal("5"),
                stock_updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                ledger_quantity=Decimal("5"), difference=Decimal("0"), movement_count=3,
                opening_operation_id=1)


@pytest.fixture
def item():
    return dict(movement_id=3, operation_id=3, kind="reversal", quantity_delta=Decimal("-2"),
                unit="grams", is_opening=False, operation_recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                reason="Stored reason", order_id=None, reverses_operation_id=2)


def test_signed_aggregates_unbounded_exact_serialization_and_frozen(summary, item):
    summary.update(status="discrepancy", ledger_quantity=Decimal("-100000000.0001"),
                   difference=Decimal("100000005.0001"))
    model = InventoryMovementHistorySummary(**summary)
    assert model.model_dump(mode="json")["ledger_quantity"] == "-100000000.0001"
    with pytest.raises(ValidationError): model.movement_count = 4
    row = InventoryMovementHistoryItem(**item)
    with pytest.raises(ValidationError): row.reason = "changed"


@pytest.mark.parametrize("field,value", [
    ("quantity_delta", 1.0), ("quantity_delta", "1"), ("quantity_delta", Decimal("NaN")),
    ("quantity_delta", Decimal("Infinity")), ("quantity_delta", Decimal("0.00001")),
    ("quantity_delta", Decimal("100000000")), ("quantity_delta", Decimal("-100000000")),
    ("unit", " "), ("unit", "x" * 51), ("unit", 1),
    ("reason", " "), ("reason", "x" * 501), ("reason", 2),
    ("operation_recorded_at", 123), ("operation_recorded_at", datetime(2026, 1, 1)),
    ("operation_recorded_at", "2026-01-01T00:00:00Z"),
    ("movement_id", True), ("operation_id", 0), ("is_opening", 1),
])
def test_strict_item_values(item, field, value):
    item[field] = value
    with pytest.raises(ValidationError): InventoryMovementHistoryItem(**item)


@pytest.mark.parametrize("field,value", [
    ("quantity_on_hand", Decimal("-1")), ("quantity_on_hand", Decimal("100000000")),
    ("ledger_quantity", Decimal("0.00001")), ("difference", 1.0), ("movement_count", True),
    ("stock_updated_at", 123), ("stock_updated_at", None), ("opening_operation_id", None),
    ("difference", None), ("ledger_quantity", None), ("movement_count", 0),
    ("status", "unknown_stock"), ("status", "uninitialized"), ("status", "discrepancy"),
])
def test_invalid_summary_states(summary, field, value):
    summary[field] = value
    with pytest.raises(ValidationError): InventoryMovementHistorySummary(**summary)


def test_page_is_not_full_ledger_and_exhausted_page_is_valid(summary, item):
    data = dict(restaurant_id=1, ingredient_id=1, name="Rice", unit="grams", is_active=True,
                reconciliation=summary, movements=[item], limit=1, next_before_movement_id=3)
    result = InventoryMovementHistoryRead(**data)
    assert result.movements[0].reverses_operation_id == 2
    data.update(movements=[], next_before_movement_id=None)
    assert InventoryMovementHistoryRead(**data).movements == ()


@pytest.mark.parametrize("case", ["duplicate", "ascending", "unit", "over_limit", "cursor", "empty_cursor", "extra"])
def test_invalid_page_invariants(summary, item, case):
    data = dict(restaurant_id=1, ingredient_id=1, name="Rice", unit="grams", is_active=True,
                reconciliation=summary, movements=[item], limit=2, next_before_movement_id=None)
    if case == "duplicate": data["movements"] = [item, item]
    if case == "ascending": data["movements"] = [dict(item, movement_id=2), item]
    if case == "unit": data["unit"] = "kg"
    if case == "over_limit": data.update(limit=1, movements=[item, dict(item, movement_id=2)])
    if case == "cursor": data["next_before_movement_id"] = 2
    if case == "empty_cursor": data.update(movements=[], next_before_movement_id=3)
    if case == "extra": data["actor_id"] = 1
    with pytest.raises(ValidationError): InventoryMovementHistoryRead(**data)


@pytest.mark.parametrize("state", ["reconciled", "unknown_stock"])
def test_response_json_roundtrip_preserves_exact_contract(summary, item, state):
    movements = [item]
    if state == "unknown_stock":
        summary.update(status=state, quantity_on_hand=None, stock_updated_at=None,
                       ledger_quantity=None, difference=None, movement_count=0,
                       opening_operation_id=None)
        movements = []
    result = InventoryMovementHistoryRead(
        restaurant_id=1, ingredient_id=1, name="Rice", unit="grams", is_active=True,
        reconciliation=summary, movements=movements, limit=50, next_before_movement_id=None,
    )
    assert InventoryMovementHistoryRead.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("timestamp", [
    123, 123.5, True, "123", "2026-01-01", "2026-01-01T00:00:00",
])
@pytest.mark.parametrize("field", ["stock_updated_at", "operation_recorded_at"])
def test_json_timestamp_rejects_numbers_dates_and_naive_values(summary, item, field, timestamp):
    result = InventoryMovementHistoryRead(
        restaurant_id=1, ingredient_id=1, name="Rice", unit="grams", is_active=True,
        reconciliation=summary, movements=[item], limit=50, next_before_movement_id=None,
    )
    data = result.model_dump(mode="json")
    target = data["reconciliation"] if field == "stock_updated_at" else data["movements"][0]
    target[field] = timestamp
    with pytest.raises(ValidationError):
        InventoryMovementHistoryRead.model_validate_json(json.dumps(data))


def test_json_explicit_offset_is_normalized_to_utc(item):
    data = InventoryMovementHistoryItem(**item).model_dump(mode="json")
    data["operation_recorded_at"] = "2026-01-01T05:00:00+05:00"
    result = InventoryMovementHistoryItem.model_validate_json(json.dumps(data))
    assert result.operation_recorded_at == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert result.model_dump(mode="json")["operation_recorded_at"] == "2026-01-01T00:00:00Z"
