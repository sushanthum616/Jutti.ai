from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext

import pytest

from app.services.inventory_reconciliation import (
    InventoryReconciliationError, calculate_inventory_reconciliation,
)


@pytest.fixture
def rows():
    return [
        dict(id=1, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0.0030"), is_active=True),
        [dict(id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("5"),
              updated_at=datetime(2026, 1, 15, tzinfo=timezone.utc))],
        [dict(id=1, restaurant_id=1, ingredient_id=1, operation_id=1,
              quantity_delta=Decimal("5"), unit="grams", is_opening=True)],
        [dict(id=1, restaurant_id=1, kind="opening", order_id=None, reverses_operation_id=None)],
    ]


def add(rows, kind, delta, *, reverses=None, order=None):
    number = len(rows[2]) + 1
    rows[2].append(dict(id=number, restaurant_id=1, ingredient_id=1, operation_id=number,
                        quantity_delta=Decimal(delta), unit="grams", is_opening=kind == "opening"))
    rows[3].append(dict(id=number, restaurant_id=1, kind=kind, order_id=order,
                        reverses_operation_id=reverses))
    return number


def test_matching_opening_is_reconciled_without_mutating_input(rows):
    before = deepcopy(rows)
    result = calculate_inventory_reconciliation(1, *rows)
    assert result.status == "reconciled"
    assert result.ledger_quantity == result.quantity_on_hand == Decimal("5")
    assert result.difference == 0
    assert result.opening_operation_id == 1
    assert rows == before


def test_unknown_and_known_zero_uninitialized_are_distinct(rows):
    rows[2:] = [[], []]
    rows[1][0]["quantity_on_hand"] = Decimal("0")
    known = calculate_inventory_reconciliation(1, *rows)
    assert known.status == "uninitialized" and known.quantity_on_hand == 0
    assert known.ledger_quantity is known.difference is known.opening_operation_id is None
    rows[1] = []
    unknown = calculate_inventory_reconciliation(1, *rows)
    assert unknown.status == "unknown_stock"
    assert unknown.quantity_on_hand is unknown.ledger_quantity is unknown.difference is unknown.stock_updated_at is None


def test_explicit_zero_opening_reconciles(rows):
    rows[1][0]["quantity_on_hand"] = rows[2][0]["quantity_delta"] = Decimal("0")
    result = calculate_inventory_reconciliation(1, *rows)
    assert result.status == "reconciled" and result.movement_count == 1
    assert result.ledger_quantity == 0


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_exact_arithmetic_signed_changes_and_reversal(rows, precision):
    rows[1][0]["quantity_on_hand"] = Decimal("99999999.9999")
    rows[2][0]["quantity_delta"] = Decimal("99999999.9999")
    receipt = add(rows, "receipt", "0.0001")
    add(rows, "waste", "-0.0001")
    add(rows, "adjustment", "-0.0001")
    add(rows, "reversal", "-0.0001", reverses=receipt)
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy())
        result = calculate_inventory_reconciliation(1, *rows)
        assert result.ledger_quantity == Decimal("99999999.9997")
        assert result.difference == Decimal("0.0002")
        assert result.status == "discrepancy"
        assert (context.prec, context.flags) == before


@pytest.mark.parametrize("saved,delta", [("7", "2"), ("3", "-2")])
def test_difference_is_saved_minus_ledger(rows, saved, delta):
    rows[1][0]["quantity_on_hand"] = Decimal(saved)
    result = calculate_inventory_reconciliation(1, *rows)
    assert result.status == "discrepancy" and result.difference == Decimal(delta)


def test_negative_ledger_is_reported_not_repaired(rows):
    add(rows, "waste", "-7")
    result = calculate_inventory_reconciliation(1, *rows)
    assert result.ledger_quantity == -2 and result.difference == 7
    assert result.status == "discrepancy"


@pytest.mark.parametrize("case,code", [
    ("missing_ingredient", "ingredient_not_found"), ("other_ingredient", "ingredient_not_found"),
    ("blank_unit", "invalid_unit"), ("duplicate_stock", "stock_ownership_inconsistent"),
    ("other_stock", "stock_ownership_inconsistent"), ("duplicate_movement", "duplicate_movement"),
    ("duplicate_operation", "duplicate_operation"), ("missing_operation", "operation_set_inconsistent"),
    ("other_movement", "history_ownership_inconsistent"), ("other_operation", "history_ownership_inconsistent"),
    ("unit", "unit_mismatch"), ("opening_flag", "opening_marker_inconsistent"),
    ("negative_opening", "movement_sign_inconsistent"), ("order", "order_reference_inconsistent"),
    ("opening_reversal_reference", "reversal_reference_inconsistent"),
    ("missing_stock", "history_without_stock"), ("multiple_openings", "opening_count_inconsistent"),
    ("missing_opening", "opening_count_inconsistent"),
])
def test_structural_errors_never_report_reconciled(rows, case, code):
    if case == "missing_ingredient": rows[0] = None
    elif case == "other_ingredient": rows[0]["restaurant_id"] = 2
    elif case == "blank_unit": rows[0]["unit"] = " "
    elif case == "duplicate_stock": rows[1].append(dict(rows[1][0], id=2))
    elif case == "other_stock": rows[1][0]["restaurant_id"] = 2
    elif case == "duplicate_movement": rows[2].append(dict(rows[2][0]))
    elif case == "duplicate_operation": rows[3].append(dict(rows[3][0]))
    elif case == "missing_operation": rows[3] = []
    elif case == "other_movement": rows[2][0]["restaurant_id"] = 2
    elif case == "other_operation": rows[3][0]["restaurant_id"] = 2
    elif case == "unit": rows[2][0]["unit"] = "kg"
    elif case == "opening_flag": rows[2][0]["is_opening"] = False
    elif case == "negative_opening": rows[2][0]["quantity_delta"] = Decimal("-1")
    elif case == "order": rows[3][0]["order_id"] = 1
    elif case == "opening_reversal_reference": rows[3][0]["reverses_operation_id"] = 2
    elif case == "missing_stock": rows[1] = []
    elif case == "multiple_openings": add(rows, "opening", "2")
    elif case == "missing_opening":
        rows[3][0]["kind"] = "receipt"
        rows[2][0]["is_opening"] = False
    before = deepcopy(rows)
    with pytest.raises(InventoryReconciliationError) as caught:
        calculate_inventory_reconciliation(1, *rows)
    assert caught.value.code == code and rows == before


@pytest.mark.parametrize("kind,delta", [("receipt", "-1"), ("waste", "1"), ("order_consumption", "1"), ("adjustment", "0")])
def test_bad_operation_sign_rejected(rows, kind, delta):
    add(rows, kind, delta, order=1 if kind == "order_consumption" else None)
    with pytest.raises(InventoryReconciliationError, match="movement_sign_inconsistent"):
        calculate_inventory_reconciliation(1, *rows)


@pytest.mark.parametrize("delta", [Decimal("NaN"), Decimal("Infinity"), Decimal("0.00001"), Decimal("100000000"), 1.25, True])
def test_invalid_quantity_rejected(rows, delta):
    rows[2][0]["quantity_delta"] = delta
    with pytest.raises(InventoryReconciliationError, match="stored_record_invalid"):
        calculate_inventory_reconciliation(1, *rows)


@pytest.mark.parametrize("case", ["missing", "opening", "wrong_delta", "double", "wrong_order", "reversal"])
def test_invalid_reversal_history_rejected(rows, case):
    original = add(rows, "receipt", "2")
    if case == "missing": original = 99
    if case == "opening": original = 1
    reversal = add(rows, "reversal", "-2", reverses=original)
    if case == "wrong_delta": rows[2][-1]["quantity_delta"] = Decimal("-1")
    if case == "double": add(rows, "reversal", "-2", reverses=original)
    if case == "wrong_order": rows[3][-1]["order_id"] = 1
    if case == "reversal": add(rows, "reversal", "2", reverses=reversal)
    with pytest.raises(InventoryReconciliationError, match="reversal_history_inconsistent"):
        calculate_inventory_reconciliation(1, *rows)


def test_consumption_reversal_and_duplicate_order_consumption(rows):
    original = add(rows, "order_consumption", "-2", order=10)
    add(rows, "reversal", "2", reverses=original, order=10)
    assert calculate_inventory_reconciliation(1, *rows).status == "reconciled"
    add(rows, "order_consumption", "-1", order=10)
    with pytest.raises(InventoryReconciliationError, match="duplicate_order_consumption"):
        calculate_inventory_reconciliation(1, *rows)
