from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, Inexact, localcontext
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import Engine

from app.schemas.inventory_waste_report import InventoryWasteReportQuery
from app.services.inventory_reconciliation import InventoryReconciliationError
from app.services.inventory_waste_report import (
    InventoryWasteReportError, build_inventory_waste_report, get_inventory_waste_report,
)


@pytest.fixture
def rows():
    recorded = datetime(2026, 1, 15, tzinfo=timezone.utc)
    return [
        dict(id=1, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0.0030"), is_active=False),
        [dict(id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("5"), updated_at=recorded)],
        [dict(id=1, restaurant_id=1, ingredient_id=1, operation_id=1,
              quantity_delta=Decimal("5"), unit="grams", is_opening=True)],
        [dict(id=1, restaurant_id=1, kind="opening", order_id=None,
              reverses_operation_id=None, reason="Stored opening", created_at=recorded)],
    ]


def add(rows, kind, delta, *, timestamp=None, reverses=None, order=None):
    number = len(rows[2]) + 1
    rows[2].append(dict(id=number, restaurant_id=1, ingredient_id=1, operation_id=number,
                        quantity_delta=Decimal(delta), unit="grams", is_opening=False))
    rows[3].append(dict(id=number, restaurant_id=1, kind=kind, order_id=order,
                        reverses_operation_id=reverses, reason="Stored reason",
                        created_at=timestamp or rows[3][0]["created_at"]))
    return number


def report(rows, start="2026-01-15", end=None, zone="UTC"):
    period = InventoryWasteReportQuery(start_date=start, end_date=end or start)
    return build_inventory_waste_report(1, dict(id=1, timezone=zone), period, *rows)


def test_exact_gross_inactive_discrepancy_and_inputs_unchanged(rows):
    add(rows, "waste", "-125.2500")
    add(rows, "waste", "-10")
    add(rows, "receipt", "20")
    add(rows, "adjustment", "-2")
    add(rows, "order_consumption", "-1", order=12)
    before = deepcopy(rows)
    result = report(rows)
    assert result.gross_recorded_waste_quantity == Decimal("135.2500")
    assert result.qualifying_waste_operation_count == 2
    assert result.reversed_qualifying_waste_count == 0
    assert result.is_active is False and result.unit == "grams"
    assert result.reconciliation.status == "discrepancy"
    assert result.reconciliation.ledger_quantity == Decimal("-113.2500")
    assert result.opening_recorded_at == rows[3][0]["created_at"]
    assert rows == before


@pytest.mark.parametrize("reverse_date", ["2026-01-15", "2026-02-15", "2026-01-01"])
def test_reversals_anywhere_preserve_original_gross(rows, reverse_date):
    original = add(rows, "waste", "-2")
    outside = add(rows, "waste", "-3", timestamp=datetime(2026, 1, 14, tzinfo=timezone.utc))
    before = report(rows)
    add(rows, "reversal", "2", reverses=original,
        timestamp=datetime.fromisoformat(reverse_date).replace(tzinfo=timezone.utc))
    add(rows, "reversal", "3", reverses=outside)
    after = report(rows)
    assert before.gross_recorded_waste_quantity == after.gross_recorded_waste_quantity == 2
    assert after.qualifying_waste_operation_count == 1
    assert after.reversed_qualifying_waste_count == 1


@pytest.mark.parametrize("zone,day,instants", [
    ("America/Los_Angeles", "2026-01-15",
     ["2026-01-15T07:59:59+00:00", "2026-01-15T08:00:00+00:00",
      "2026-01-16T07:59:59+00:00", "2026-01-16T08:00:00+00:00"]),
    ("America/Los_Angeles", "2026-03-08",
     ["2026-03-08T07:59:59+00:00", "2026-03-08T08:00:00+00:00",
      "2026-03-09T06:59:59+00:00", "2026-03-09T07:00:00+00:00"]),
    ("America/Los_Angeles", "2026-11-01",
     ["2026-11-01T06:59:59+00:00", "2026-11-01T07:00:00+00:00",
      "2026-11-02T07:59:59+00:00", "2026-11-02T08:00:00+00:00"]),
])
def test_local_day_midnight_and_both_dst_directions(rows, zone, day, instants):
    for timestamp in instants:
        add(rows, "waste", "-1", timestamp=datetime.fromisoformat(timestamp))
    result = report(rows, day, zone=zone)
    assert result.gross_recorded_waste_quantity == 2
    assert result.qualifying_waste_operation_count == 2


def test_current_timezone_change_reassigns_recorded_date(rows):
    add(rows, "waste", "-2", timestamp=datetime(2026, 1, 15, 1, tzinfo=timezone.utc))
    assert report(rows).gross_recorded_waste_quantity == 2
    assert report(rows, zone="America/Los_Angeles").gross_recorded_waste_quantity == 0


def test_future_stored_timestamp_and_later_visible_original(rows):
    assert report(rows, "2099-01-01").gross_recorded_waste_quantity == 0
    add(rows, "waste", "-2", timestamp=datetime(2099, 1, 1, tzinfo=timezone.utc))
    assert report(rows, "2099-01-01").gross_recorded_waste_quantity == 2
    first = report(rows)
    add(rows, "waste", "-1")
    assert first.gross_recorded_waste_quantity == 0
    assert report(rows).gross_recorded_waste_quantity == 1


def test_unknown_uninitialized_and_empty_initialized_period(rows):
    result = report(rows, "2025-01-01")
    assert result.gross_recorded_waste_quantity == 0
    assert result.coverage == "recorded_entries_only"
    rows[2:] = [[], []]
    for status in ["uninitialized", "unknown_stock"]:
        result = report(rows)
        assert result.reconciliation.status == status
        assert result.coverage == "ledger_unavailable"
        assert result.gross_recorded_waste_quantity is result.opening_recorded_at is None
        assert result.qualifying_waste_operation_count == result.reversed_qualifying_waste_count == 0
        rows[1] = []


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_oversized_totals_and_negation_ignore_ambient_precision(rows, precision):
    add(rows, "waste", "-99999999.9999")
    add(rows, "waste", "-99999999.9999")
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy())
        result = report(rows)
        assert result.gross_recorded_waste_quantity == Decimal("199999999.9998")
        assert result.model_dump(mode="json")["gross_recorded_waste_quantity"] == "199999999.9998"
        assert (context.prec, context.flags) == before


def test_full_ledger_not_bounded_history_page(rows):
    original = add(rows, "waste", "-2")
    add(rows, "reversal", "2", reverses=original)
    for _ in range(60):
        add(rows, "receipt", "1")
    result = report(rows)
    assert result.qualifying_waste_operation_count == result.reversed_qualifying_waste_count == 1
    assert result.gross_recorded_waste_quantity == 2
    assert result.reconciliation.movement_count == 63


@pytest.mark.parametrize("field,value", [
    ("reason", ""), ("reason", " "), ("reason", "x" * 501),
    ("created_at", datetime(2025, 1, 1)), ("created_at", "2025-01-01T00:00:00Z"),
])
def test_off_window_metadata_corruption_fails(rows, field, value):
    add(rows, "receipt", "1", timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc))
    rows[3][-1][field] = value
    with pytest.raises(ValidationError):
        report(rows)


def test_off_window_unit_corruption_and_invalid_zone_fail(rows):
    add(rows, "receipt", "1", timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc))
    rows[2][-1]["unit"] = "kg"
    with pytest.raises(InventoryReconciliationError):
        report(rows)
    with pytest.raises(ValidationError):
        report(rows, zone="invalid/zone")


def test_timezone_overflow_propagates(rows):
    add(rows, "waste", "-1", timestamp=datetime.max.replace(tzinfo=timezone.utc))
    with pytest.raises(OverflowError):
        report(rows, "9999-12-31", zone="Pacific/Kiritimati")


def fresh_session():
    session = MagicMock()
    session.in_transaction.return_value = False
    session.new = session.dirty = session.deleted = []
    session.get_bind.return_value = MagicMock(spec=Engine)
    session.get_bind.return_value.dialect = MagicMock(name="dialect")
    session.get_bind.return_value.dialect.name = "postgresql"
    return session


@pytest.mark.parametrize("period", [
    {"start_date": "2026-01-16", "end_date": "2026-01-15"},
    {"start_date": datetime(2026, 1, 15), "end_date": date(2026, 1, 15)},
    {"start_date": "2026-01-15", "end_date": "2026-01-15", "timezone": "UTC"},
    InventoryWasteReportQuery.model_construct(start_date=datetime(2026, 1, 15), end_date=date(2026, 1, 15)),
])
def test_invalid_raw_period_rejected_before_session_ownership(period):
    session = MagicMock()
    with pytest.raises(ValidationError):
        get_inventory_waste_report(session, 1, 1, period)
    assert session.mock_calls == []


def test_bypassed_model_extra_and_mutation_rejected_before_sql():
    period = InventoryWasteReportQuery(start_date="2026-01-15", end_date="2026-01-15")
    for extra in [False, True]:
        copied = period.model_copy()
        if extra:
            object.__setattr__(copied, "__pydantic_extra__", {"timezone": "UTC"})
        else:
            object.__setattr__(copied, "end_date", date(2026, 1, 14))
        session = MagicMock()
        with pytest.raises(ValidationError):
            get_inventory_waste_report(session, 1, 1, copied)
        assert session.mock_calls == []


@pytest.mark.parametrize("state", ["transaction", "new", "dirty", "deleted", "sqlite", "connection"])
def test_session_guards_preserve_caller(state):
    session = fresh_session()
    session.in_transaction.return_value = state == "transaction"
    if state in {"new", "dirty", "deleted"}:
        setattr(session, state, [object()])
    if state == "sqlite":
        session.get_bind.return_value.dialect.name = "sqlite"
    if state == "connection":
        session.get_bind.return_value = MagicMock()
    with pytest.raises(InventoryWasteReportError):
        get_inventory_waste_report(session, 1, 1, InventoryWasteReportQuery(start_date="2026-01-15", end_date="2026-01-15"))
    session.rollback.assert_not_called()
    session.connection.assert_not_called()


@pytest.mark.parametrize("failure", [None, "restaurant", "metadata", "connection", "execute", "loader"])
def test_snapshot_setup_and_rollback_on_materialization_or_failure(rows, monkeypatch, failure):
    session = fresh_session()
    period = InventoryWasteReportQuery(start_date="2026-01-15", end_date="2026-01-15")
    events = []
    def restaurant(active, identifier):
        assert identifier == 1
        active.execute.assert_called_once()
        assert str(active.execute.call_args.args[0]) == "SET TRANSACTION READ ONLY"
        active.rollback.assert_not_called()
        events.append("restaurant")
        return None if failure == "restaurant" else dict(id=1, timezone="UTC")
    def loader(active, identifier):
        assert events == ["restaurant"]
        active.rollback.assert_not_called()
        if failure == "loader":
            raise RuntimeError()
        return rows
    monkeypatch.setattr("app.services.inventory_waste_report.load_waste_report_restaurant", restaurant)
    monkeypatch.setattr("app.services.inventory_waste_report.load_inventory_reconciliation", loader)
    if failure == "metadata":
        rows[3][0]["reason"] = " "
    if failure in {"connection", "execute"}:
        getattr(session, failure).side_effect = RuntimeError()
    if failure:
        with pytest.raises((InventoryWasteReportError, ValidationError, RuntimeError)):
            get_inventory_waste_report(session, 1, 1, period)
    else:
        assert get_inventory_waste_report(session, 1, 1, period).gross_recorded_waste_quantity == 0
    session.connection.assert_called_once_with(execution_options={"isolation_level": "REPEATABLE READ"})
    session.rollback.assert_called_once_with()
    session.flush.assert_not_called()
    session.commit.assert_not_called()


def test_repository_core_selected_columns_no_identity_map():
    from app.repositories.inventory_waste_report import load_waste_report_restaurant
    session = MagicMock()
    load_waste_report_restaurant(session, 1)
    statement = session.execute.call_args.args[0]
    assert [column.name for column in statement.selected_columns] == ["id", "timezone"]
    session.get.assert_not_called()


@pytest.mark.parametrize("case", ["missing_restaurant", "missing_ingredient", "foreign_ingredient"])
def test_safe_missing_scoped_records(rows, case):
    restaurant = None if case == "missing_restaurant" else dict(id=1, timezone="UTC")
    if case == "missing_ingredient":
        rows[0] = None
    if case == "foreign_ingredient":
        rows[0]["restaurant_id"] = 2
    period = InventoryWasteReportQuery(start_date="2026-01-15", end_date="2026-01-15")
    with pytest.raises((InventoryWasteReportError, InventoryReconciliationError)) as caught:
        build_inventory_waste_report(1, restaurant, period, *rows)
    assert caught.value.code == "ingredient_not_found"


@pytest.mark.parametrize("restaurant_id,ingredient_id", [(True, 1), (0, 1), (1, True), (1, 2147483648)])
def test_invalid_identifiers_rejected_before_session(restaurant_id, ingredient_id):
    session = MagicMock()
    period = InventoryWasteReportQuery(start_date="2026-01-15", end_date="2026-01-15")
    with pytest.raises(ValidationError):
        get_inventory_waste_report(session, restaurant_id, ingredient_id, period)
    assert session.mock_calls == []


def test_recorded_times_need_not_follow_ids_or_opening(rows):
    original = add(rows, "waste", "-2", timestamp=datetime(2026, 1, 14, tzinfo=timezone.utc))
    add(rows, "reversal", "2", reverses=original,
        timestamp=datetime(2026, 1, 13, tzinfo=timezone.utc))
    result = report(rows, "2026-01-14")
    assert result.gross_recorded_waste_quantity == 2
    assert result.reversed_qualifying_waste_count == 1
    assert result.opening_recorded_at.date() > result.end_date


def test_invalid_off_window_reversal_is_not_filtered_out(rows):
    original = add(rows, "waste", "-2")
    add(rows, "reversal", "3", reverses=original,
        timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc))
    with pytest.raises(InventoryReconciliationError, match="reversal_history_inconsistent"):
        report(rows)
