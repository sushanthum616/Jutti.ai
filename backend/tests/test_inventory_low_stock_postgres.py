"""Read-service verification in an explicitly opted-in, migrated scratch database.

All fixture data is synthetic and owned by this test. The service must issue one
scalar SELECT, leave pending ORM work alone, and never own transaction lifecycle.
No development database, public API, threshold writer or stock mutation is tested.
"""
from datetime import datetime, timezone
from decimal import Decimal
from ipaddress import ip_address
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, event, func, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import sessionmaker

from app.models import Base, Ingredient, Inventory, InventoryThreshold, Restaurant
from app.services.inventory_low_stock import InventoryLowStockConsistencyError, get_inventory_low_stock

HEAD = "9eaf31c8d742"
SAVED_AT = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)


def guarded_url(raw):
    try:
        url = make_url(raw)
    except (ArgumentError, TypeError):
        raise ValueError("Invalid scratch target") from None
    if (url.drivername != "postgresql+psycopg"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_") or url.query):
        raise ValueError("Unsafe scratch target")
    return url


def verify_peer(connection, unused_record):
    address = getattr(connection.info, "hostaddr", None)
    if not isinstance(address, str) or not ip_address(address).is_loopback:
        raise ValueError("Unverified local scratch peer")


@pytest.mark.parametrize("raw", [None, "invalid", "postgresql://localhost/restropilot_seed_test_read",
    "postgresql+psycopg://localhost/restropilot", "postgresql+psycopg://remote.example/restropilot_seed_test_read",
    "postgresql+psycopg:///restropilot_seed_test_read", "postgresql+psycopg://localhost/restropilot_seed_test_read?hostaddr=203.0.113.1"])
def test_read_fixture_refuses_unsafe_database_targets(raw):
    with pytest.raises(ValueError):
        guarded_url(raw)


def snapshot(engine):
    with engine.connect() as c:
        # Decimal NaN is deliberately non-reflexive. Capture exact stored text
        # for decimal values so an unchanged corrupt NaN can still be compared.
        rows = {table.name: [tuple(str(value) if isinstance(value, Decimal) else value
                                  for value in row)
                             for row in c.execute(select(table).order_by(table.c.id))]
                for table in Base.metadata.sorted_tables}
        sequences = {}
        quote = engine.dialect.identifier_preparer.quote
        for name in inspect(c).get_sequence_names(schema="public"):
            sequences[name] = tuple(c.exec_driver_sql(
                f"SELECT last_value, is_called FROM public.{quote(name)}").one())
        return rows, sequences


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    try:
        url = guarded_url(raw)
    except ValueError:
        pytest.fail("Refusing unsafe scratch database target.", pytrace=False)
    script = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")))
    assert script.get_current_head() == HEAD and len(Base.metadata.tables) == 17
    engine = create_engine(url, hide_parameters=True, connect_args={
        "options": "-c lock_timeout=8000 -c statement_timeout=15000",
    })
    event.listen(engine, "connect", verify_peer)
    owned = False
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == url.database
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [HEAD]
            assert set(inspect(c).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)
        owned = True
        ids, balances, policies = {}, {}, {}
        with engine.begin() as c:
            restaurant_id = c.scalar(insert(Restaurant).values(name="Synthetic low-stock demo", currency="USD", timezone="UTC").returning(Restaurant.id))
            other_id = c.scalar(insert(Restaurant).values(name="Synthetic other restaurant", currency="USD", timezone="UTC").returning(Restaurant.id))
            empty_id = c.scalar(insert(Restaurant).values(name="Synthetic empty restaurant", currency="USD", timezone="UTC").returning(Restaurant.id))
            for name, active, stock, threshold in [
                ("below", True, "9.0000", "10.0000"),
                ("boundary", True, "10.0000", "10.0000"),
                ("above", True, "10.0001", "10.0000"),
                ("unknown_configured", True, None, "10.0000"),
                ("unconfigured", True, "0.0000", None),
                ("unknown_unconfigured", True, None, None),
                ("inactive", False, "5.0000", "0.0000"),
                ("zero", True, "0.0000", "0.0000"),
                ("inactive_missing", False, None, None),
            ]:
                identifier = c.scalar(insert(Ingredient).values(restaurant_id=restaurant_id,
                    name=name, unit="grams", unit_cost=Decimal("1"), is_active=active).returning(Ingredient.id))
                ids[name] = identifier
                if stock is not None:
                    balances[name] = c.scalar(insert(Inventory).values(restaurant_id=restaurant_id,
                        ingredient_id=identifier, quantity_on_hand=Decimal(stock), updated_at=SAVED_AT).returning(Inventory.id))
                if threshold is not None:
                    policies[name] = c.scalar(insert(InventoryThreshold).values(restaurant_id=restaurant_id,
                        ingredient_id=identifier, threshold_quantity=Decimal(threshold), unit="grams").returning(InventoryThreshold.id))
            foreign_ingredient = c.scalar(insert(Ingredient).values(restaurant_id=other_id,
                name="Other restaurant ingredient", unit="grams", unit_cost=Decimal("1"), is_active=True).returning(Ingredient.id))
            c.execute(insert(Inventory).values(restaurant_id=other_id, ingredient_id=foreign_ingredient,
                quantity_on_hand=Decimal("2"), updated_at=SAVED_AT))
            c.execute(insert(InventoryThreshold).values(restaurant_id=other_id, ingredient_id=foreign_ingredient,
                threshold_quantity=Decimal("1"), unit="grams"))
        yield SimpleNamespace(engine=engine, factory=sessionmaker(bind=engine, autoflush=True),
            restaurant_id=restaurant_id, other_id=other_id, empty_id=empty_id, ids=ids,
            balances=balances, policies=policies, foreign_ingredient=foreign_ingredient)
    finally:
        if owned:
            with engine.begin() as c:
                for table in reversed(Base.metadata.sorted_tables):
                    c.execute(delete(table))
            with engine.connect() as c:
                assert all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)
        engine.dispose()


def read(db, restaurant_id=None, session=None):
    """Every ordinary read leaves all business rows and sequence state unchanged."""
    before = snapshot(db.engine)
    statements = []
    own_session = session is None
    session = db.factory() if own_session else session
    previous_transaction = session.get_transaction()

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def forbidden(*args):
        raise AssertionError("Read service must not flush, commit, or roll back")

    event.listen(db.engine, "before_cursor_execute", capture)
    for name in ("before_flush", "before_commit", "after_rollback"):
        event.listen(session, name, forbidden)
    try:
        return get_inventory_low_stock(session, db.restaurant_id if restaurant_id is None else restaurant_id)
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
        for name in ("before_flush", "before_commit", "after_rollback"):
            event.remove(session, name, forbidden)
        if previous_transaction is not None:
            assert session.get_transaction() is previous_transaction
        assert len(statements) == 1
        assert statements[0].lstrip().upper().startswith("SELECT")
        assert "FOR UPDATE" not in statements[0].upper()
        assert snapshot(db.engine) == before
        if own_session:
            session.close()


def test_all_statuses_exact_facts_sorted_and_other_restaurant_excluded(db):
    result = read(db)
    assert result.restaurant_id == db.restaurant_id
    assert [r.ingredient_id for r in result.ingredients] == sorted(db.ids.values())
    rows = {r.name: r for r in result.ingredients}
    assert {name: row.status for name, row in rows.items()} == {
        "below": "low_stock", "boundary": "low_stock", "above": "above_threshold",
        "unknown_configured": "unknown_stock", "unconfigured": "unconfigured",
        "unknown_unconfigured": "unknown_stock", "inactive": "inactive", "zero": "low_stock", "inactive_missing": "inactive",
    }
    assert rows["boundary"].quantity_on_hand == rows["boundary"].threshold_quantity == Decimal("10.0000")
    assert rows["above"].quantity_on_hand == Decimal("10.0001")
    assert rows["unknown_configured"].quantity_on_hand is rows["unknown_configured"].stock_updated_at is None
    assert rows["unknown_configured"].threshold_quantity == Decimal("10.0000")
    assert rows["unconfigured"].threshold_quantity is rows["unconfigured"].threshold_unit is None
    assert rows["zero"].quantity_on_hand == rows["zero"].threshold_quantity == Decimal("0.0000")
    assert rows["inactive_missing"].quantity_on_hand is rows["inactive_missing"].threshold_quantity is None
    assert rows["below"].stock_updated_at == SAVED_AT
    assert read(db) == result
    wire = result.model_dump(mode="json")
    assert wire["ingredients"][0]["quantity_on_hand"] == "9.0000"
    assert wire["ingredients"][0]["threshold_quantity"] == "10.0000"


def test_missing_restaurant_is_none_but_existing_empty_has_empty_assessment(db):
    assert read(db, 2147483647) is None
    empty = read(db, db.empty_id)
    assert empty.restaurant_id == db.empty_id and empty.ingredients == ()
    assert read(db, db.other_id).ingredients[0].name == "Other restaurant ingredient"


@pytest.mark.parametrize("direction", ["foreign_child", "foreign_parent", "empty_parent"])
def test_cross_restaurant_balance_is_not_disguised_as_missing_or_omitted(db, direction):
    restaurant_id, ingredient_id = (
        (db.other_id, db.ids["unknown_unconfigured"]) if direction == "foreign_child" else
        (db.restaurant_id if direction == "foreign_parent" else db.empty_id, db.foreign_ingredient)
    )
    with db.engine.begin() as c:
        c.execute(insert(Inventory).values(restaurant_id=restaurant_id, ingredient_id=ingredient_id,
            quantity_on_hand=Decimal("3"), updated_at=SAVED_AT))
    target = db.empty_id if direction == "empty_parent" else db.restaurant_id
    with pytest.raises(InventoryLowStockConsistencyError) as caught:
        read(db, target)
    assert str(caught.value) == "low_stock_state_inconsistent"


@pytest.mark.parametrize("name", ["below", "inactive", "unknown_configured"])
def test_stale_unit_policy_fails_even_without_stock_or_on_inactive_ingredient(db, name):
    with db.engine.begin() as c:
        c.execute(update(Ingredient).where(Ingredient.id == db.ids[name]).values(unit="kilograms"))
    with pytest.raises(InventoryLowStockConsistencyError):
        read(db)


@pytest.mark.parametrize("unit", ["", "   ", "\u00a0"])
def test_invalid_current_unit_is_rejected_without_stock_or_policy(db, unit):
    with db.engine.begin() as c:
        c.execute(update(Ingredient).where(Ingredient.id == db.ids["inactive_missing"]).values(unit=unit))
    with pytest.raises(InventoryLowStockConsistencyError):
        read(db)


def test_postgres_nan_balance_is_not_classified_as_healthy_or_unknown(db):
    with db.engine.begin() as c:
        c.execute(update(Inventory).where(Inventory.id == db.balances["below"]).values(quantity_on_hand=Decimal("NaN")))
    with pytest.raises(InventoryLowStockConsistencyError):
        read(db)


def test_read_uses_database_scalars_without_refreshing_stale_orm_objects(db):
    with db.factory() as session:
        balance = session.get(Inventory, db.balances["below"])
        policy = session.get(InventoryThreshold, db.policies["below"])
        with db.engine.begin() as c:
            c.execute(update(Inventory).where(Inventory.id == balance.id).values(quantity_on_hand=Decimal("12.0000")))
            c.execute(update(InventoryThreshold).where(InventoryThreshold.id == policy.id).values(threshold_quantity=Decimal("11.0000")))
        item = next(r for r in read(db, session=session).ingredients if r.ingredient_id == db.ids["below"])
        assert (item.quantity_on_hand, item.threshold_quantity, item.status) == (Decimal("12.0000"), Decimal("11.0000"), "above_threshold")
        assert balance.quantity_on_hand == Decimal("9.0000") and policy.threshold_quantity == Decimal("10.0000")


def test_pending_new_dirty_and_deleted_orm_work_and_transaction_are_preserved(db):
    with db.factory() as session:
        balance = session.get(Inventory, db.balances["below"])
        ingredient = session.get(Ingredient, db.ids["below"])
        policy = session.get(InventoryThreshold, db.policies["below"])
        balance.quantity_on_hand = Decimal("2.0000")
        ingredient.name = "Pending name"
        pending = Restaurant(name="Unflushed synthetic", currency="USD", timezone="UTC")
        session.add(pending)
        session.delete(policy)
        pending_sets = tuple(set(getattr(session, name)) for name in ("new", "dirty", "deleted"))
        transaction = session.get_transaction()
        row = next(r for r in read(db, session=session).ingredients if r.ingredient_id == db.ids["below"])
        assert (row.name, row.quantity_on_hand, row.threshold_quantity) == ("below", Decimal("9.0000"), Decimal("10.0000"))
        assert tuple(set(getattr(session, name)) for name in ("new", "dirty", "deleted")) == pending_sets
        assert session.get_transaction() is transaction
        assert pending.id is None and balance.quantity_on_hand == Decimal("2.0000")
        assert ingredient.name == "Pending name" and policy in session.deleted


def test_atomic_concurrent_update_cannot_mix_stock_and_threshold_snapshots(db):
    changed = False
    captured = []

    def update_after_statement(connection, cursor, statement, parameters, context, executemany):
        nonlocal changed
        if changed:
            return
        captured.append(statement)
        assert statement.lstrip().upper().startswith("SELECT")
        changed = True
        # Reader has executed its only query. Another committed transaction now
        # changes both facts; fetching must still return the exact old pair.
        with db.engine.begin() as c:
            c.execute(update(Inventory).where(Inventory.id == db.balances["below"]).values(quantity_on_hand=Decimal("99.0000")))
            c.execute(update(InventoryThreshold).where(InventoryThreshold.id == db.policies["below"]).values(threshold_quantity=Decimal("1000.0000")))

    with db.factory() as session:
        event.listen(db.engine, "after_cursor_execute", update_after_statement)
        try:
            old = get_inventory_low_stock(session, db.restaurant_id)
        finally:
            event.remove(db.engine, "after_cursor_execute", update_after_statement)
        old_item = next(r for r in old.ingredients if r.ingredient_id == db.ids["below"])
        assert changed and len(captured) == 1
        assert (old_item.quantity_on_hand, old_item.threshold_quantity) == (Decimal("9.0000"), Decimal("10.0000"))
        new_item = next(r for r in read(db, session=session).ingredients if r.ingredient_id == db.ids["below"])
        assert (new_item.quantity_on_hand, new_item.threshold_quantity) == (Decimal("99.0000"), Decimal("1000.0000"))
        assert old_item.status == new_item.status == "low_stock"


def test_existing_repeatable_read_transaction_keeps_its_snapshot(db):
    with db.factory() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        first = read(db, session=session)
        with db.engine.begin() as c:
            c.execute(update(Inventory).where(Inventory.id == db.balances["below"]).values(quantity_on_hand=Decimal("12.0000")))
            c.execute(update(InventoryThreshold).where(InventoryThreshold.id == db.policies["below"]).values(threshold_quantity=Decimal("11.0000")))
        assert read(db, session=session) == first
        assert session.connection().get_isolation_level() == "REPEATABLE READ"


def test_already_flushed_caller_changes_are_visible_without_committing_them(db):
    before = snapshot(db.engine)
    with db.factory() as session:
        balance = session.get(Inventory, db.balances["below"])
        balance.quantity_on_hand = Decimal("2.0000")
        session.flush()
        row = next(r for r in read(db, session=session).ingredients if r.ingredient_id == db.ids["below"])
        assert row.quantity_on_hand == Decimal("2.0000")
        assert session.in_transaction()
        assert snapshot(db.engine) == before
    assert snapshot(db.engine) == before
