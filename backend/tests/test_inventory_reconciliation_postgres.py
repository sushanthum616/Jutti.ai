"""Reconciliation against an empty, migrated local scratch PostgreSQL DB."""

from decimal import Decimal
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, event, func, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import Base, Ingredient, Inventory, InventoryMovement, InventoryOperation, Restaurant, User
from app.schemas.inventory_opening import InventoryOpeningRequest
from app.seed import seed_demo
from sqlalchemy.exc import DBAPIError
from app.services.inventory_opening import record_inventory_opening
from app.services.inventory_reconciliation import InventoryReconciliationError, reconcile_inventory


@pytest.fixture
def opening_db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    url = make_url(raw)
    if (url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")):
        pytest.fail("Refusing to test outside a local restropilot_seed_test_* database.", pytrace=False)
    head = ScriptDirectory.from_config(
        Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    ).get_current_head()
    engine = create_engine(url, hide_parameters=True, connect_args={
        "options": "-c lock_timeout=5000 -c statement_timeout=10000",
    })
    safe_to_clean = False
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == url.database
            assert head and connection.scalar(text("SELECT version_num FROM alembic_version")) == head
            assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all(connection.scalar(select(func.count()).select_from(table)) == 0
                       for table in Base.metadata.sorted_tables)
        safe_to_clean = True
        with Session(engine) as session, session.begin():
            seed_demo(session)
        with engine.connect() as connection:
            stock = connection.execute(select(Inventory.__table__).order_by(Inventory.id)).mappings().first()
            ingredient = connection.execute(select(Ingredient.__table__).where(
                Ingredient.id == stock["ingredient_id"],
            )).mappings().one()
            actor_id = connection.scalar(select(User.id))
        request = InventoryOpeningRequest(
            ingredient_id=ingredient["id"], idempotency_key=uuid4(),
            expected_quantity_on_hand=stock["quantity_on_hand"], expected_unit=ingredient["unit"],
            expected_updated_at=stock["updated_at"], reason="Reviewed synthetic opening",
        )
        yield {"engine": engine, "restaurant": stock["restaurant_id"], "actor": actor_id,
               "request": request}
    finally:
        if safe_to_clean:
            with engine.begin() as connection:
                assert connection.scalar(text("SELECT current_database()")) == url.database
                for table in reversed(Base.metadata.sorted_tables):
                    connection.execute(delete(table))
        engine.dispose()


def snapshot(db):
    with db["engine"].connect() as connection:
        return {table.name: list(connection.execute(select(table).order_by(table.c.id)).tuples())
                for table in Base.metadata.sorted_tables}



def reconcile(db):
    with Session(db["engine"]) as session:
        return reconcile_inventory(session, db["restaurant"], db["request"].ingredient_id)


def open_balance(db):
    with Session(db["engine"]) as session:
        return record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])


def receipt(db, quantity=Decimal("2")):
    with db["engine"].begin() as conn:
        operation = conn.scalar(InventoryOperation.__table__.insert().values(
            restaurant_id=db["restaurant"], kind="receipt", idempotency_key=uuid4(),
            request_fingerprint="a" * 64, recorded_by_user_id=db["actor"], reason="Synthetic receipt",
        ).returning(InventoryOperation.id))
        conn.execute(InventoryMovement.__table__.insert().values(
            restaurant_id=db["restaurant"], ingredient_id=db["request"].ingredient_id,
            operation_id=operation, quantity_delta=quantity, unit="grams", is_opening=False,
        ))
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=Inventory.quantity_on_hand + quantity))


def test_seed_is_uninitialized_and_opening_reconciles(opening_db):
    db = opening_db
    before = snapshot(db)
    result = reconcile(db)
    assert result.status == "uninitialized"
    assert result.ledger_quantity is result.difference is None
    assert snapshot(db) == before
    original = open_balance(db)
    receipt(db)
    before = snapshot(db)
    result = reconcile(db)
    assert result.status == "reconciled" and result.movement_count == 2
    assert result.opening_operation_id == original.operation_id
    assert result.ledger_quantity == db["request"].expected_quantity_on_hand + 2
    assert snapshot(db) == before


def test_missing_balance_stays_unknown(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(delete(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id))
    before = snapshot(db)
    assert reconcile(db).status == "unknown_stock"
    assert snapshot(db) == before


def test_mismatch_reports_exact_difference_without_repair(opening_db):
    db = opening_db
    open_balance(db)
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=Decimal("1")))
    before = snapshot(db)
    result = reconcile(db)
    assert result.status == "discrepancy"
    assert result.difference == Decimal("1") - db["request"].expected_quantity_on_hand
    assert snapshot(db) == before


def test_existing_cross_restaurant_balance_is_not_hidden(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        other = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        conn.execute(Inventory.__table__.insert().values(
            restaurant_id=other, ingredient_id=db["request"].ingredient_id, quantity_on_hand=1,
        ))
    before = snapshot(db)
    with pytest.raises(InventoryReconciliationError, match="stock_ownership_inconsistent"):
        reconcile(db)
    assert snapshot(db) == before


@pytest.mark.parametrize("change", ["unit", "sign", "opening_marker"])
def test_structural_history_errors_are_reported(opening_db, change):
    db = opening_db
    opening = open_balance(db)
    with db["engine"].begin() as conn:
        if change == "unit":
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == opening.movement_id)
                         .values(unit="kilograms"))
        elif change == "opening_marker":
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == opening.movement_id)
                         .values(is_opening=False))
        else:
            conn.execute(update(InventoryOperation).where(InventoryOperation.id == opening.operation_id)
                         .values(kind="waste"))
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == opening.movement_id)
                         .values(is_opening=False))
    before = snapshot(db)
    with pytest.raises(InventoryReconciliationError):
        reconcile(db)
    assert snapshot(db) == before


def test_reader_uses_read_only_repeatable_snapshot_and_never_commits(opening_db):
    db = opening_db
    observed = []

    def inspect_transaction(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().startswith("SELECT ingredients."):
            with conn.connection.driver_connection.cursor() as check:
                check.execute("SHOW transaction_read_only")
                readonly = check.fetchone()[0]
                check.execute("SHOW transaction_isolation")
                isolation = check.fetchone()[0]
            observed.append((readonly, isolation))

    with Session(db["engine"]) as session:
        def no_commit(unused):
            pytest.fail("Reconciliation must not commit")
        def no_flush(*args):
            pytest.fail("Reconciliation must not flush")
        event.listen(session, "before_commit", no_commit)
        event.listen(session, "before_flush", no_flush)
        event.listen(db["engine"], "before_cursor_execute", inspect_transaction)
        try:
            reconcile_inventory(session, db["restaurant"], db["request"].ingredient_id)
            assert not session.in_transaction()
        finally:
            event.remove(db["engine"], "before_cursor_execute", inspect_transaction)
    assert observed == [("on", "repeatable read")]


def test_concurrent_receipt_does_not_mix_old_balance_and_new_ledger(opening_db):
    db = opening_db
    open_balance(db)
    changed = False

    def after_balance(conn, cursor, statement, params, context, executemany):
        nonlocal changed
        if not changed and statement.lstrip().startswith("SELECT inventory."):
            changed = True
            receipt(db)

    event.listen(db["engine"], "after_cursor_execute", after_balance)
    try:
        result = reconcile(db)
    finally:
        event.remove(db["engine"], "after_cursor_execute", after_balance)
    assert changed and result.status == "reconciled"
    assert result.ledger_quantity == db["request"].expected_quantity_on_hand
    later = reconcile(db)
    assert later.status == "reconciled"
    assert later.ledger_quantity == result.ledger_quantity + 2


def test_database_read_only_setting_blocks_accidental_writes(opening_db, monkeypatch):
    db = opening_db
    before = snapshot(db)
    def bad_loader(session, ingredient_id):
        session.execute(update(Inventory).where(Inventory.ingredient_id == ingredient_id)
                        .values(quantity_on_hand=0))
    monkeypatch.setattr("app.services.inventory_reconciliation.load_inventory_reconciliation", bad_loader)
    with pytest.raises(DBAPIError) as caught:
        reconcile(db)
    assert caught.value.orig.sqlstate == "25006"
    assert snapshot(db) == before


def test_fresh_session_guard_preserves_pending_work(opening_db):
    db = opening_db
    with Session(db["engine"]) as session:
        item = Restaurant(name="Pending", currency="USD", timezone="UTC")
        session.add(item)
        with pytest.raises(InventoryReconciliationError, match="fresh_session_required"):
            reconcile_inventory(session, db["restaurant"], db["request"].ingredient_id)
        assert item in session.new
        session.rollback()


def test_wrong_restaurant_and_missing_ingredient_rejected(opening_db):
    db = opening_db
    for rest, ingredient in [(2147483647, db["request"].ingredient_id), (db["restaurant"], 2147483647)]:
        with Session(db["engine"]) as session:
            with pytest.raises(InventoryReconciliationError, match="ingredient_not_found"):
                reconcile_inventory(session, rest, ingredient)
            assert not session.in_transaction()
