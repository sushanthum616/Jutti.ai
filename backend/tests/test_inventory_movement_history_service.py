from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, localcontext
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import Engine

from app.services.inventory_movement_history import (
    InventoryMovementHistoryError, build_inventory_movement_history, get_inventory_movement_history,
)
from app.services.inventory_reconciliation import InventoryReconciliationError


@pytest.fixture
def rows():
    recorded = datetime(2026, 1, 15, tzinfo=timezone(timedelta(hours=5)))
    return [
        dict(id=1, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0.0030"), is_active=False),
        [dict(id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("5"), updated_at=recorded)],
        [dict(id=1, restaurant_id=1, ingredient_id=1, operation_id=1,
              quantity_delta=Decimal("5"), unit="grams", is_opening=True)],
        [dict(id=1, restaurant_id=1, kind="opening", order_id=None,
              reverses_operation_id=None, reason=" Opening as stored ", created_at=recorded)],
    ]


def add(rows, kind, delta, *, order=None, reverses=None, number=None):
    number = number or max(row["id"] for row in rows[2]) + 1
    rows[2].append(dict(id=number, restaurant_id=1, ingredient_id=1, operation_id=number,
                        quantity_delta=Decimal(delta), unit="grams", is_opening=kind == "opening"))
    rows[3].append(dict(id=number, restaurant_id=1, kind=kind, order_id=order,
                        reverses_operation_id=reverses, reason="Stored reason",
                        created_at=rows[3][0]["created_at"]))
    return number


def test_full_shape_exact_quantities_utc_and_inactive_no_mutation(rows):
    before = deepcopy(rows)
    result = build_inventory_movement_history(1, *rows)
    assert result.model_dump(mode="json") == dict(
        restaurant_id=1, ingredient_id=1, name="Rice", unit="grams", is_active=False,
        reconciliation=dict(status="reconciled", quantity_on_hand="5.0000",
                            stock_updated_at="2026-01-14T19:00:00Z", ledger_quantity="5.0000",
                            difference="0.0000", movement_count=1, opening_operation_id=1),
        movements=[dict(movement_id=1, operation_id=1, kind="opening", quantity_delta="5.0000",
                        unit="grams", is_opening=True, operation_recorded_at="2026-01-14T19:00:00Z",
                        reason=" Opening as stored ", order_id=None, reverses_operation_id=None)],
        limit=50, next_before_movement_id=None,
    )
    assert rows == before


def test_unknown_uninitialized_and_explicit_zero_opening(rows):
    rows[1][0]["quantity_on_hand"] = rows[2][0]["quantity_delta"] = Decimal("-0")
    assert build_inventory_movement_history(1, *rows).model_dump(mode="json")["reconciliation"]["ledger_quantity"] == "0.0000"
    rows[2:] = [[], []]
    known = build_inventory_movement_history(1, *rows)
    assert known.reconciliation.status == "uninitialized" and known.reconciliation.quantity_on_hand == 0
    rows[1] = []
    unknown = build_inventory_movement_history(1, *rows)
    assert unknown.reconciliation.status == "unknown_stock"
    assert unknown.reconciliation.quantity_on_hand is unknown.reconciliation.stock_updated_at is None


def test_reversal_parent_and_opening_can_be_off_page(rows):
    original = add(rows, "order_consumption", "-2", order=12, number=9)
    add(rows, "reversal", "2", order=12, reverses=original, number=20)
    result = build_inventory_movement_history(1, *rows, limit=1)
    assert result.reconciliation.status == "reconciled"
    assert result.reconciliation.opening_operation_id == 1
    assert result.reconciliation.movement_count == 3
    assert result.movements[0].reverses_operation_id == 9
    assert result.movements[0].order_id == 12
    assert result.next_before_movement_id == 20


def test_exclusive_nonexistent_cursor_order_and_exhaustion(rows):
    add(rows, "receipt", "1", number=10)
    add(rows, "waste", "-1", number=30)
    rows[2].reverse()
    result = build_inventory_movement_history(1, *rows, limit=1, before_movement_id=25)
    assert [row.movement_id for row in result.movements] == [10]
    assert result.next_before_movement_id == 10
    last = build_inventory_movement_history(1, *rows, limit=1, before_movement_id=10)
    assert [row.movement_id for row in last.movements] == [1]
    assert last.next_before_movement_id is None
    empty = build_inventory_movement_history(1, *rows, before_movement_id=1)
    assert empty.movements == () and empty.next_before_movement_id is None
    assert empty.reconciliation == result.reconciliation


@pytest.mark.parametrize("field,value", [
    ("reason", ""), ("reason", " "), ("reason", "x" * 501), ("reason", 3),
    ("created_at", datetime(2026, 1, 1)), ("created_at", 123),
    ("created_at", "2026-01-01T00:00:00Z"),
])
def test_off_page_parent_metadata_is_always_validated(rows, field, value):
    add(rows, "receipt", "1")
    rows[3][0][field] = value
    before = deepcopy(rows)
    with pytest.raises(ValidationError):
        build_inventory_movement_history(1, *rows, limit=1)
    assert rows == before


@pytest.mark.parametrize("field,value", [
    ("unit", "kg"), ("restaurant_id", 2), ("quantity_delta", Decimal("0.00001")),
    ("is_opening", False),
])
def test_off_page_structural_corruption_is_not_hidden(rows, field, value):
    add(rows, "receipt", "1")
    rows[2][0][field] = value
    with pytest.raises(InventoryReconciliationError):
        build_inventory_movement_history(1, *rows, limit=1)


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_oversized_signed_aggregate_exact_under_hostile_context(rows, precision):
    rows[2][0]["quantity_delta"] = Decimal("99999999.9999")
    add(rows, "receipt", "99999999.9999")
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy())
        result = build_inventory_movement_history(1, *rows)
        assert result.reconciliation.ledger_quantity == Decimal("199999999.9998")
        assert result.reconciliation.difference == Decimal("-199999994.9998")
        assert result.reconciliation.status == "discrepancy"
        assert (context.prec, context.flags) == before


def test_negative_ledger_and_saved_minus_ledger(rows):
    add(rows, "waste", "-7")
    result = build_inventory_movement_history(1, *rows)
    assert result.reconciliation.ledger_quantity == -2
    assert result.reconciliation.difference == 7
    assert result.reconciliation.status == "discrepancy"


@pytest.mark.parametrize("case", ["missing", "foreign", "unit_cost", "balance", "numeric_timestamp"])
def test_inherited_complete_record_validation(rows, case):
    if case == "missing": rows[0] = None
    if case == "foreign": rows[0]["restaurant_id"] = 2
    if case == "unit_cost": rows[0]["unit_cost"] = Decimal("-1")
    if case == "balance": rows[1][0]["quantity_on_hand"] = Decimal("-1")
    if case == "numeric_timestamp": rows[1][0]["updated_at"] = 123
    with pytest.raises((InventoryReconciliationError, ValidationError)):
        build_inventory_movement_history(1, *rows)


@pytest.mark.parametrize("kwargs", [
    {"restaurant_id": True}, {"ingredient_id": 0}, {"ingredient_id": 2147483648},
    {"limit": 0}, {"limit": 101}, {"limit": True}, {"limit": "2"},
    {"before_movement_id": 0}, {"before_movement_id": True}, {"before_movement_id": 2147483648},
])
def test_invalid_arguments_leave_session_untouched(kwargs):
    session = MagicMock()
    args = dict(restaurant_id=1, ingredient_id=1)
    args.update(kwargs)
    with pytest.raises(ValidationError):
        get_inventory_movement_history(session, **args)
    assert session.mock_calls == []


@pytest.mark.parametrize("state", ["transaction", "new", "dirty", "deleted"])
def test_fresh_guard_does_not_rollback_caller(state):
    session = MagicMock()
    session.in_transaction.return_value = state == "transaction"
    session.new = [object()] if state == "new" else []
    session.dirty = [object()] if state == "dirty" else []
    session.deleted = [object()] if state == "deleted" else []
    with pytest.raises(InventoryMovementHistoryError, match="fresh_session_required"):
        get_inventory_movement_history(session, 1, 1)
    session.rollback.assert_not_called()
    session.connection.assert_not_called()


def fresh_session():
    session = MagicMock()
    session.in_transaction.return_value = False
    session.new = session.dirty = session.deleted = []
    session.get_bind.return_value = MagicMock(spec=Engine)
    session.get_bind.return_value.dialect = MagicMock()
    session.get_bind.return_value.dialect.name = "postgresql"
    return session


def test_non_postgresql_guard_leaves_session_untouched():
    session = fresh_session()
    session.get_bind.return_value.dialect.name = "sqlite"
    with pytest.raises(InventoryMovementHistoryError, match="postgresql_engine_required"):
        get_inventory_movement_history(session, 1, 1)
    session.rollback.assert_not_called()


@pytest.mark.parametrize("failure", [False, True])
def test_owned_transaction_rolls_back_after_materialization_or_failure(rows, monkeypatch, failure):
    session = fresh_session()
    if failure: rows[3][0]["reason"] = " "
    def load(active, ingredient_id):
        active.rollback.assert_not_called()
        assert ingredient_id == 1
        return rows
    monkeypatch.setattr("app.services.inventory_movement_history.load_inventory_reconciliation", load)
    if failure:
        with pytest.raises(ValidationError):
            get_inventory_movement_history(session, 1, 1)
    else:
        result = get_inventory_movement_history(session, 1, 1)
        assert result.reconciliation.status == "reconciled"
    session.connection.assert_called_once_with(execution_options={"isolation_level": "REPEATABLE READ"})
    assert str(session.execute.call_args.args[0]) == "SET TRANSACTION READ ONLY"
    session.rollback.assert_called_once_with()
    session.flush.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.parametrize("field", ["reason", "created_at"])
def test_missing_off_page_parent_metadata_fails_safely(rows, field):
    add(rows, "receipt", "1")
    del rows[3][0][field]
    with pytest.raises(ValidationError):
        build_inventory_movement_history(1, *rows, limit=1)


@pytest.mark.parametrize("step", ["connection", "execute"])
def test_setup_failure_rolls_back_owned_transaction(step):
    session = fresh_session()
    getattr(session, step).side_effect = RuntimeError("synthetic setup failure")
    with pytest.raises(RuntimeError):
        get_inventory_movement_history(session, 1, 1)
    session.rollback.assert_called_once_with()
