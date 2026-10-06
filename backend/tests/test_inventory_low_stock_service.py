"""Database-free coverage of the scalar loader and internal read service."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError
from sqlalchemy.sql.sqltypes import DateTime, Numeric

from app.repositories.inventory_low_stock import get_inventory_low_stock_rows
from app.services.inventory_low_stock import (
    InventoryLowStockConsistencyError, get_inventory_low_stock,
)


FACT_FIELDS = ("row_id", "restaurant_id", "ingredient_id", "name", "unit",
               "is_active", "quantity_on_hand", "updated_at", "threshold_quantity")
STAMP = datetime(2026, 10, 1, tzinfo=timezone.utc)


def fact(tag=None, **values):
    return {"selected_restaurant_id": 1, "fact_tag": tag,
            **dict.fromkeys(FACT_FIELDS), **values}


def ingredient(identifier=7, **values):
    data = dict(row_id=identifier, restaurant_id=1,
                name="Flour", unit="kg", is_active=True)
    data.update(values)
    return fact("ingredient", **data)


def balance(identifier=7, **values):
    data = dict(row_id=20, restaurant_id=1, ingredient_id=identifier,
                quantity_on_hand=Decimal("2.0000"), updated_at=STAMP)
    data.update(values)
    return fact("inventory", **data)


def threshold(identifier=7, **values):
    data = dict(row_id=30, restaurant_id=1, ingredient_id=identifier,
                threshold_quantity=Decimal("2.0000"), unit="kg")
    data.update(values)
    return fact("threshold", **data)


class FakeSession:
    def __init__(self, rows, error=None):
        self.rows = rows
        self.error = error
        self.statements = []
        self.suppressed = False
        self.consumed = False

    @property
    @contextmanager
    def no_autoflush(self):
        assert not self.suppressed
        self.suppressed = True
        try:
            yield
        finally:
            self.suppressed = False

    def execute(self, statement):
        assert self.suppressed
        self.statements.append(statement)
        if self.error:
            raise self.error
        return self

    def mappings(self):
        assert self.suppressed
        return self

    def __iter__(self):
        assert self.suppressed
        self.consumed = True
        return iter(self.rows)

    def flush(self):
        pytest.fail("Service must not flush")

    def commit(self):
        pytest.fail("Service must not commit")

    def rollback(self):
        pytest.fail("Service must not roll back")

    def begin(self):
        pytest.fail("Service must not begin a transaction")

    def expire(self, *args):
        pytest.fail("Service must not expire state")

    def refresh(self, *args):
        pytest.fail("Service must not refresh state")


def test_repository_uses_one_typed_scalar_select_preserving_both_child_scopes():
    session = FakeSession([fact()])
    assert get_inventory_low_stock_rows(session, 1) == [fact()]
    assert len(session.statements) == 1
    assert session.consumed and not session.suppressed
    statement = session.statements[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert sql.count("UNION ALL") == 2
    assert "LEFT OUTER JOIN" in sql
    assert "inventory.restaurant_id =" in sql and "OR inventory.ingredient_id IN" in sql
    assert "inventory_thresholds.restaurant_id =" in sql and "OR inventory_thresholds.ingredient_id IN" in sql
    assert "ingredients.restaurant_id =" in sql and "restaurants.id =" in sql
    for unwanted in ("DISTINCT", "GROUP BY", "FOR UPDATE", "json", "unit_cost"):
        assert unwanted not in sql
    columns = statement.selected_columns
    assert isinstance(columns.quantity_on_hand.type, Numeric)
    assert isinstance(columns.threshold_quantity.type, Numeric)
    assert isinstance(columns.updated_at.type, DateTime) and columns.updated_at.type.timezone


@pytest.mark.parametrize("identifier", [True, False, "1", 0, -1, 2147483648, None, 1.0])
def test_invalid_restaurant_id_fails_before_session_access(identifier):
    with pytest.raises(InventoryLowStockConsistencyError):
        get_inventory_low_stock(object(), identifier)


def test_missing_and_existing_empty_restaurants_are_distinct():
    missing = FakeSession([])
    empty = FakeSession([fact()])
    assert get_inventory_low_stock(missing, 1) is None
    result = get_inventory_low_stock(empty, 1)
    assert result.restaurant_id == 1 and result.ingredients == ()
    assert len(missing.statements) == len(empty.statements) == 1


def test_service_statuses_and_exact_loaded_values_without_input_mutation():
    rows = [ingredient(9), ingredient(7), balance(7), threshold(7),
            ingredient(11), balance(11, row_id=21), ingredient(12, is_active=False),
            ingredient(13), balance(13, row_id=22, quantity_on_hand=Decimal("3")),
            threshold(13, row_id=31)]
    before = deepcopy(rows)
    session = FakeSession(rows)
    result = get_inventory_low_stock(session, 1)
    assert [item.ingredient_id for item in result.ingredients] == [7, 9, 11, 12, 13]
    assert [item.status for item in result.ingredients] == [
        "low_stock", "unknown_stock", "unconfigured", "inactive", "above_threshold",
    ]
    assert result.ingredients[0].quantity_on_hand == Decimal("2.0000")
    assert type(result.ingredients[0].quantity_on_hand) is Decimal
    assert result.ingredients[0].stock_updated_at == STAMP
    assert result.ingredients[1].quantity_on_hand is None
    assert rows == before and len(session.statements) == 1


def test_exact_dto_projection_excludes_threshold_physical_id(monkeypatch):
    import app.services.inventory_low_stock as service
    observed = []
    calculator = service.calculate_inventory_low_stock

    def inspect_projection(rid, ingredients, inventory, thresholds):
        observed.append((ingredients, inventory, thresholds))
        assert set(ingredients[0]) == {"id", "restaurant_id", "name", "unit", "is_active"}
        assert set(inventory[0]) == {"id", "restaurant_id", "ingredient_id", "quantity_on_hand", "updated_at"}
        assert set(thresholds[0]) == {"restaurant_id", "ingredient_id", "threshold_quantity", "unit"}
        assert type(inventory[0]["quantity_on_hand"]) is Decimal
        assert inventory[0]["updated_at"] is STAMP
        return calculator(rid, ingredients, inventory, thresholds)

    monkeypatch.setattr(service, "calculate_inventory_low_stock", inspect_projection)
    get_inventory_low_stock(FakeSession([ingredient(), balance(), threshold()]), 1)
    assert len(observed) == 1


@pytest.mark.parametrize("child", [balance, threshold])
@pytest.mark.parametrize("changes", [{"restaurant_id": 2}, {"ingredient_id": 999}])
def test_foreign_links_in_both_directions_and_orphans_are_rejected(child, changes):
    row = child()
    row.update(changes)
    with pytest.raises(InventoryLowStockConsistencyError):
        get_inventory_low_stock(FakeSession([ingredient(), row]), 1)


@pytest.mark.parametrize("rows", [
    [ingredient(), ingredient()],
    [ingredient(), balance(), balance()],
    [ingredient(), threshold(), threshold()],
    [ingredient(), ingredient(8), threshold(), threshold(8)],
    [ingredient(), threshold(row_id=True)],
    [ingredient(), balance(quantity_on_hand=Decimal("-1"))],
    [ingredient(), threshold(threshold_quantity=Decimal("NaN"))],
    [ingredient(), balance(updated_at=datetime(2026, 10, 1))],
    [ingredient(), threshold(unit="lbs")],
    [ingredient(unit=" ")],
    [fact("unexpected")],
    [fact([], row_id=1)],
    [fact(selected_restaurant_id=True)],
    [fact(selected_restaurant_id=2)],
    [fact(row_id=1)],
    [fact(), fact()],
    [fact(), ingredient()],
    [ingredient(), fact()],
    [ingredient(quantity_on_hand=Decimal("1"))],
    [balance()],
    [threshold()],
    [{"selected_restaurant_id": 1, "fact_tag": None}],
    [{**fact(), "unexpected": None}],
])
def test_malformed_or_inconsistent_loaded_facts_fail_closed(rows):
    with pytest.raises(InventoryLowStockConsistencyError):
        get_inventory_low_stock(FakeSession(rows), 1)


def test_database_exceptions_propagate_and_autoflush_scope_exits():
    error = OperationalError("read failed", {}, RuntimeError("offline"))
    session = FakeSession([], error=error)
    with pytest.raises(OperationalError) as caught:
        get_inventory_low_stock(session, 1)
    assert caught.value is error
    assert not session.suppressed
