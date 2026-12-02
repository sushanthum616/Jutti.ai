"""Opening the takeaway demo ledger, in an empty migrated local scratch PostgreSQL DB."""

import os
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, func, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import open_takeaway_ledger as ledger
from app.models import (
    Base,
    Inventory,
    InventoryMovement,
    InventoryOperation,
    Restaurant,
    User,
)
from app.schemas.inventory_receipt import InventoryReceiptRequest
from app.seed import seed_demo
from app.services.inventory_receipt import record_inventory_receipt
from app.services.inventory_reconciliation import reconcile_inventory


def test_opening_key_is_stable_and_specific():
    assert ledger.opening_key(1, 7) == ledger.opening_key(1, 7)
    assert len({ledger.opening_key(1, 7), ledger.opening_key(2, 7), ledger.opening_key(1, 8)}) == 3


def test_main_refuses_non_local_database(monkeypatch, capsys):
    from app.core import database

    monkeypatch.setattr(database, "engine",
                        create_engine("postgresql+psycopg://user:pw@db.example.com/restropilot"))
    assert ledger.main([]) == 1
    assert "only local PostgreSQL" in capsys.readouterr().out


@pytest.fixture
def db():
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
            restaurant_id = connection.scalar(select(Restaurant.id).order_by(Restaurant.id))
        yield engine, restaurant_id
    finally:
        if safe_to_clean:
            with engine.begin() as connection:
                assert connection.scalar(text("SELECT current_database()")) == url.database
                for table in reversed(Base.metadata.sorted_tables):
                    connection.execute(delete(table))
        engine.dispose()


def stock(engine, restaurant_id):
    with engine.connect() as connection:
        return connection.execute(
            select(Inventory.ingredient_id, Inventory.quantity_on_hand, Inventory.updated_at)
            .where(Inventory.restaurant_id == restaurant_id).order_by(Inventory.ingredient_id)
        ).all()


def ledger_rows(engine):
    with engine.connect() as connection:
        return (connection.execute(select(InventoryOperation.__table__).order_by(InventoryOperation.id)).all(),
                connection.execute(select(InventoryMovement.__table__).order_by(InventoryMovement.id)).all())


def status(engine, restaurant_id, ingredient_id):
    with Session(engine) as session:
        return reconcile_inventory(session, restaurant_id, ingredient_id).status


def test_opens_every_balance_at_its_saved_quantity_without_changing_it(db):
    engine, restaurant_id = db
    before = stock(engine, restaurant_id)
    assert before and all(status(engine, restaurant_id, row.ingredient_id) == "uninitialized"
                          for row in before)

    summary = ledger.open_restaurant_ledger(engine, restaurant_id)

    assert summary == ledger.OpeningSummary(restaurant_id, opened=len(before), already_open=0)
    assert stock(engine, restaurant_id) == before
    operations, movements = ledger_rows(engine)
    with engine.connect() as connection:
        manager = connection.scalar(select(User.id).where(User.role == "manager"))
    assert {op.kind for op in operations} == {"opening"}
    assert {op.recorded_by_user_id for op in operations} == {manager}
    assert {op.reason for op in operations} == {ledger.REASON}
    assert {op.idempotency_key for op in operations} == {
        ledger.opening_key(restaurant_id, row.ingredient_id) for row in before
    }
    assert {(m.ingredient_id, m.quantity_delta) for m in movements} == {
        (row.ingredient_id, row.quantity_on_hand) for row in before
    }
    assert all(status(engine, restaurant_id, row.ingredient_id) == "reconciled" for row in before)


def test_rerun_skips_opened_ingredients_and_changes_nothing(db):
    engine, restaurant_id = db
    ledger.open_restaurant_ledger(engine, restaurant_id)
    before = ledger_rows(engine), stock(engine, restaurant_id)

    summary = ledger.open_restaurant_ledger(engine, restaurant_id)

    assert summary.opened == 0 and summary.already_open == len(before[1])
    assert (ledger_rows(engine), stock(engine, restaurant_id)) == before


def test_receipt_works_after_opening_and_rerun_still_skips(db):
    engine, restaurant_id = db
    ledger.open_restaurant_ledger(engine, restaurant_id)
    target = stock(engine, restaurant_id)[0]
    with engine.connect() as connection:
        manager = connection.scalar(select(User.id).where(User.role == "manager"))
    with Session(engine) as session:
        record_inventory_receipt(session, restaurant_id, manager, InventoryReceiptRequest(
            ingredient_id=target.ingredient_id, idempotency_key=uuid4(),
            quantity=Decimal("250.0000"), unit="grams", reason="Test delivery",
        ))

    summary = ledger.open_restaurant_ledger(engine, restaurant_id)

    assert summary.opened == 0
    assert stock(engine, restaurant_id)[0].quantity_on_hand == target.quantity_on_hand + 250
    assert status(engine, restaurant_id, target.ingredient_id) == "reconciled"


def test_opens_in_batches_when_there_are_many_ingredients(db, monkeypatch):
    engine, restaurant_id = db
    monkeypatch.setattr(ledger, "MAX_OPENING_BATCH_ITEMS", 2)
    count = len(stock(engine, restaurant_id))
    assert count > 2

    assert ledger.open_restaurant_ledger(engine, restaurant_id).opened == count
    assert len(ledger_rows(engine)[1]) == count


def test_refuses_without_an_active_manager_and_writes_nothing(db):
    engine, restaurant_id = db
    with engine.begin() as connection:
        connection.execute(update(User).values(is_active=False))

    with pytest.raises(RuntimeError, match="no active owner or manager"):
        ledger.open_restaurant_ledger(engine, restaurant_id)
    assert ledger_rows(engine) == ([], [])


def test_finds_only_takeaway_restaurants(db):
    engine, restaurant_id = db
    assert ledger.takeaway_restaurant_ids(engine) == []
    with engine.begin() as connection:
        connection.execute(update(Restaurant).where(Restaurant.id == restaurant_id)
                           .values(name="Takeaway R2 (demo)"))
    assert ledger.takeaway_restaurant_ids(engine) == [restaurant_id]
