from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.inventory_waste_report import InventoryWasteReportQuery, InventoryWasteReportRead


@pytest.fixture
def payload():
    return dict(
        restaurant_id=1, ingredient_id=1, name="Rice", unit="grams", is_active=False,
        start_date="2026-01-15", end_date="2026-01-15", timezone="UTC",
        calculation_basis="recorded_gross_waste_before_corrections",
        gross_recorded_waste_quantity=Decimal("2.1250"), qualifying_waste_operation_count=1,
        reversed_qualifying_waste_count=0, coverage="recorded_entries_only",
        opening_recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        reconciliation=dict(status="discrepancy", quantity_on_hand=Decimal("5"),
                            stock_updated_at=datetime(2026, 1, 15, tzinfo=timezone.utc),
                            ledger_quantity=Decimal("2.875"), difference=Decimal("2.125"),
                            movement_count=2, opening_operation_id=1),
    )


def test_exact_keys_strings_dates_timestamps_roundtrip_frozen(payload):
    model = InventoryWasteReportRead(**payload)
    encoded = model.model_dump(mode="json")
    assert set(encoded) == set(payload)
    assert encoded["gross_recorded_waste_quantity"] == "2.1250"
    assert encoded["start_date"] == "2026-01-15"
    assert encoded["opening_recorded_at"] == "2026-01-01T00:00:00Z"
    assert InventoryWasteReportRead.model_validate_json(model.model_dump_json()) == model
    with pytest.raises(ValidationError):
        model.unit = "kg"
    with pytest.raises(ValidationError):
        model.reconciliation.status = "reconciled"


@pytest.mark.parametrize("field,value", [
    ("unit", " "), ("unit", 1), ("timezone", "Unknown/zone"),
    ("gross_recorded_waste_quantity", "2"), ("gross_recorded_waste_quantity", 2.0),
    ("gross_recorded_waste_quantity", Decimal("-1")),
    ("gross_recorded_waste_quantity", Decimal("0.00001")),
    ("gross_recorded_waste_quantity", Decimal("NaN")),
    ("qualifying_waste_operation_count", True), ("qualifying_waste_operation_count", "1"),
    ("qualifying_waste_operation_count", 0), ("qualifying_waste_operation_count", 2),
    ("reversed_qualifying_waste_count", 2), ("reversed_qualifying_waste_count", -1),
    ("coverage", "ledger_unavailable"), ("opening_recorded_at", None),
    ("opening_recorded_at", datetime(2026, 1, 1)),
    ("gross_recorded_waste_quantity", None), ("gross_recorded_waste_quantity", Decimal("0")),
    ("calculation_basis", "net_waste"), ("extra", "forbidden"),
])
def test_invalid_representation_or_cross_field_state(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError):
        InventoryWasteReportRead(**payload)


@pytest.mark.parametrize("status", ["unknown_stock", "uninitialized"])
def test_unavailable_requires_null_gross_opening_and_zero_counts(payload, status):
    payload.update(gross_recorded_waste_quantity=None, opening_recorded_at=None,
                   qualifying_waste_operation_count=0, coverage="ledger_unavailable")
    payload["reconciliation"].update(
        status=status, ledger_quantity=None, difference=None, movement_count=0, opening_operation_id=None,
    )
    if status == "unknown_stock":
        payload["reconciliation"].update(quantity_on_hand=None, stock_updated_at=None)
    model = InventoryWasteReportRead(**payload)
    assert model.gross_recorded_waste_quantity is None
    for field, value in [("gross_recorded_waste_quantity", Decimal("0")),
                         ("qualifying_waste_operation_count", 1),
                         ("reversed_qualifying_waste_count", 1),
                         ("opening_recorded_at", datetime(2026, 1, 1, tzinfo=timezone.utc))]:
        changed = dict(payload, **{field: value})
        with pytest.raises(ValidationError):
            InventoryWasteReportRead(**changed)


@pytest.mark.parametrize("dates", [
    {"start_date": "2026-01-01"},
    {"start_date": "2026-01-02", "end_date": "2026-01-01"},
    {"start_date": "2026-01-01", "end_date": "2027-01-02"},
    {"start_date": "2026-02-30", "end_date": "2026-03-01"},
    {"start_date": "2026-01-01T00:00:00Z", "end_date": "2026-01-01"},
])
def test_explicit_valid_calendar_date_range_required(dates):
    with pytest.raises(ValidationError):
        InventoryWasteReportQuery(**dates)


def test_inclusive_366_days_and_future_dates():
    InventoryWasteReportQuery(start_date="2026-01-01", end_date="2027-01-01")
    InventoryWasteReportQuery(start_date="2099-01-01", end_date="2099-01-01")


def test_reversed_count_requires_enough_full_history_rows(payload):
    payload["reversed_qualifying_waste_count"] = 1
    with pytest.raises(ValidationError):
        InventoryWasteReportRead(**payload)
    payload["reconciliation"]["movement_count"] = 3
    assert InventoryWasteReportRead(**payload).reversed_qualifying_waste_count == 1


def test_initialized_zero_quantity_and_counts(payload):
    payload.update(gross_recorded_waste_quantity=Decimal("-0"), qualifying_waste_operation_count=0)
    result = InventoryWasteReportRead(**payload)
    assert result.model_dump(mode="json")["gross_recorded_waste_quantity"] == "0.0000"
