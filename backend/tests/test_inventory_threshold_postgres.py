"""Opt-in constraints and isolated transactional revision cycle on owned scratch DB.

Never creates a database. Every fixture starts empty at the exact migrated head;
synthetic rows and transactional DDL roll back. No current-unit, caller authority,
or strict input-scale validation is claimed by these storage constraints.
"""
from ipaddress import ip_address
import os
from pathlib import Path
from decimal import Decimal

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import create_engine, delete, event, func, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, DataError, IntegrityError

from app.models import Base, Ingredient, Inventory, InventoryThreshold, Restaurant
from app.schemas.inventory_low_stock import InventoryLowStockThreshold

HEAD = "c82d9f1a640e"
THRESHOLD_REVISION = "66026180a7bf"
PARENT = "b73e96a4812f"


def scratch_database_url(raw):
    try:
        url = make_url(raw)
    except (ArgumentError, TypeError):
        raise ValueError("Invalid scratch database URL") from None
    if (url.drivername != "postgresql+psycopg"
            or url.host not in {"localhost", "127.0.0.1", "::1"}
            or not (url.database or "").startswith("restropilot_seed_test_") or url.query):
        raise ValueError("Unsafe scratch database destination")
    return url


def require_loopback_address(address):
    try:
        if not isinstance(address, str) or not ip_address(address).is_loopback:
            raise ValueError("Non-loopback database peer")
    except (ValueError, TypeError):
        raise ValueError("Non-loopback database peer") from None


def verify_scratch_connection(connection, unused_record):
    require_loopback_address(getattr(connection.info, "hostaddr", None))


@pytest.mark.parametrize("raw", [
    None, "invalid", "postgresql://localhost/restropilot_seed_test_threshold",
    "postgresql+psycopg://remote.example/restropilot_seed_test_threshold",
    "postgresql+psycopg://localhost/restropilot",
    "postgresql+psycopg:///restropilot_seed_test_threshold",
] + [f"postgresql+psycopg://localhost/restropilot_seed_test_threshold?{query}" for query in (
    "host=remote.example", "hostaddr=203.0.113.1", "service=other", "options=-c%20search_path=other",
)])
def test_guard_refuses_unsafe_targets_and_overrides(raw):
    with pytest.raises(ValueError):
        scratch_database_url(raw)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_guard_accepts_local_scratch_target(host):
    assert scratch_database_url(f"postgresql+psycopg://{host}/restropilot_seed_test_threshold").database == "restropilot_seed_test_threshold"


@pytest.mark.parametrize("address", [None, "", "localhost", "203.0.113.1", "172.18.0.2", b"127.0.0.1"])
def test_guard_refuses_unverified_effective_peer(address):
    with pytest.raises(ValueError):
        require_loopback_address(address)


@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
def test_guard_accepts_effective_loopback_peer(address):
    require_loopback_address(address)


def all_tables_empty(c):
    return all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    try:
        url = scratch_database_url(raw)
    except ValueError:
        pytest.fail("Refusing non-local/non-scratch database or URL overrides.", pytrace=False)
    script = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")))
    assert script.get_current_head() == HEAD
    assert len(Base.metadata.tables) == 19
    engine = create_engine(url, hide_parameters=True, connect_args={"options": "-c lock_timeout=8000 -c statement_timeout=15000"})
    event.listen(engine, "connect", verify_scratch_connection)
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == url.database
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [HEAD]
            assert set(inspect(c).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all_tables_empty(c), "Threshold tests require empty application tables."
            c.rollback()
            outer = c.begin()
            try:
                restaurants = [c.scalar(insert(Restaurant).values(name=f"Threshold restaurant {i}", currency="USD", timezone="UTC").returning(Restaurant.id)) for i in range(2)]
                ingredients = [c.scalar(insert(Ingredient).values(restaurant_id=r, name=f"Threshold ingredient {i}", unit="grams", unit_cost=1).returning(Ingredient.id)) for i, r in enumerate(restaurants)]
                yield dict(c=c, restaurants=restaurants, ingredients=ingredients, script=script)
            finally:
                outer.rollback()
                assert all_tables_empty(c)
                c.rollback()
    finally:
        engine.dispose()


def threshold(db, **changes):
    values = dict(restaurant_id=db["restaurants"][0], ingredient_id=db["ingredients"][0], threshold_quantity=Decimal("1.2500"), unit="grams")
    values.update(changes)
    return db["c"].scalar(insert(InventoryThreshold).values(**values).returning(InventoryThreshold.id))


def rejected(db, action, sqlstate, constraint=None):
    with pytest.raises((IntegrityError, DataError)) as caught:
        with db["c"].begin_nested():
            action()
    assert caught.value.orig.sqlstate == sqlstate
    if constraint:
        assert caught.value.orig.diag.constraint_name == constraint


def test_database_schema_matches_all_models(db):
    context = MigrationContext.configure(db["c"], opts={"compare_type": True, "compare_server_default": True})
    assert compare_metadata(context, Base.metadata) == []


@pytest.mark.parametrize("quantity", [Decimal("0.0000"), Decimal("99999999.9999")])
def test_explicit_zero_and_maximum_policy_can_precede_stock(db, quantity):
    assert db["c"].scalar(select(func.count()).select_from(Inventory)) == 0
    identifier = threshold(db, threshold_quantity=quantity)
    assert db["c"].scalar(select(InventoryThreshold.threshold_quantity).where(InventoryThreshold.id == identifier)) == quantity
    assert db["c"].scalar(select(func.count()).select_from(Inventory)) == 0


def test_only_one_threshold_per_scoped_ingredient(db):
    threshold(db)
    rejected(db, lambda: threshold(db), "23505", "uq_inventory_thresholds_restaurant_ingredient")
    threshold(db, restaurant_id=db["restaurants"][1], ingredient_id=db["ingredients"][1])
    assert db["c"].scalar(select(func.count()).select_from(InventoryThreshold)) == 2


@pytest.mark.parametrize("changes", [{"ingredient_id": 2147483647}, {"restaurant_id": 2147483647}])
def test_missing_parents_rejected(db, changes):
    rejected(db, lambda: threshold(db, **changes), "23503")


def test_cross_restaurant_ingredient_rejected(db):
    rejected(db, lambda: threshold(db, ingredient_id=db["ingredients"][1]), "23503", "fk_inventory_thresholds_restaurant_ingredient")


@pytest.mark.parametrize("field", ["id", "restaurant_id", "ingredient_id", "threshold_quantity", "unit"])
def test_null_fields_rejected(db, field):
    rejected(db, lambda: threshold(db, **{field: None}), "23502")


def test_omitted_quantity_has_no_default(db):
    rejected(db, lambda: db["c"].execute(insert(InventoryThreshold).values(restaurant_id=db["restaurants"][0], ingredient_id=db["ingredients"][0], unit="grams")), "23502")


@pytest.mark.parametrize("quantity,sqlstate", [("-0.0001", "23514"), ("NaN", "23514"), ("Infinity", "22003"), ("-Infinity", "22003"), ("100000000", "22003")])
def test_negative_nan_nonfinite_and_overflow_rejected(db, quantity, sqlstate):
    rejected(db, lambda: threshold(db, threshold_quantity=Decimal(quantity)), sqlstate)


@pytest.mark.parametrize("unit", ["", " ", "\t\r\n"])
def test_blank_units_rejected(db, unit):
    rejected(db, lambda: threshold(db, unit=unit), "23514", "ck_inventory_thresholds_unit")


def test_overlength_unit_rejected(db):
    rejected(db, lambda: threshold(db, unit="g" * 51), "22001")


@pytest.mark.parametrize("unit", ["grams", "Grams", " grams ", "g" * 50])
def test_unit_snapshot_is_exact_and_may_be_stale(db, unit):
    identifier = threshold(db, unit=unit)
    db["c"].execute(update(Ingredient).where(Ingredient.id == db["ingredients"][0]).values(unit="kilograms"))
    assert db["c"].scalar(select(InventoryThreshold.unit).where(InventoryThreshold.id == identifier)) == unit


@pytest.mark.parametrize("model,index", [(Ingredient, "ingredients"), (Restaurant, "restaurants")])
def test_threshold_restricts_parent_deletion(db, model, index):
    threshold(db)
    rejected(db, lambda: db["c"].execute(delete(model).where(model.id == db[index][0])), "23503")


def test_storage_rounds_excess_scale_but_dto_rejects_original_input(db):
    original = Decimal("1.23456")
    identifier = threshold(db, threshold_quantity=original)
    assert db["c"].scalar(select(InventoryThreshold.threshold_quantity).where(InventoryThreshold.id == identifier)) == Decimal("1.2346")
    with pytest.raises(ValidationError):
        InventoryLowStockThreshold(restaurant_id=db["restaurants"][0], ingredient_id=db["ingredients"][0], threshold_quantity=original, unit="grams")
    # A future writer must validate the original input before sending it to SQL.


def business_snapshot(c):
    return {t.name: c.execute(select(t).order_by(*t.primary_key.columns)).all()
            for t in Base.metadata.sorted_tables if t.name not in {"inventory_thresholds",
                "inventory_threshold_commands", "inventory_threshold_configuration_events"}}


def old_sequences(c):
    return c.execute(text("SELECT sequencename, last_value FROM pg_sequences WHERE schemaname = current_schema() AND sequencename NOT IN ('inventory_thresholds_id_seq', 'inventory_threshold_commands_id_seq', 'inventory_threshold_configuration_events_id_seq') ORDER BY sequencename")).all()


def test_isolated_transactional_revision_cycle_preserves_business_rows_and_old_sequences(db):
    c = db["c"]
    # The fixture already owns synthetic restaurant/ingredient rows. The demo
    # seed deliberately rejects unrelated data, so add a representative balance
    # directly within this rollback-only scratch transaction instead.
    c.execute(insert(Inventory).values(
        restaurant_id=db["restaurants"][0], ingredient_id=db["ingredients"][0],
        quantity_on_hand=Decimal("17.2500"),
    ))
    threshold(db)
    before = business_snapshot(c)
    sequences = old_sequences(c)
    module = db["script"].get_revision(THRESHOLD_REVISION).module
    successor = db["script"].get_revision("9eaf31c8d742").module
    foundation = db["script"].get_revision("54e79c2ab610").module
    # Verification tables have no threshold dependency and stay present during
    # this historical inventory-only roundtrip.
    # Invoke the frozen revision on this already guarded connection: the project
    # env creates its own engine, so it must not be used for fixture-bound DDL.
    with Operations.context(MigrationContext.configure(c)):
        # Unwind only the later dependent schema before testing frozen 660.
        foundation.downgrade()
        successor.downgrade()
        module.downgrade()
    c.execute(text("UPDATE alembic_version SET version_num = :parent WHERE version_num = :head"), dict(parent=PARENT, head=HEAD))
    assert c.scalar(text("SELECT version_num FROM alembic_version")) == PARENT
    assert "inventory_thresholds" not in inspect(c).get_table_names()
    assert business_snapshot(c) == before and old_sequences(c) == sequences
    with Operations.context(MigrationContext.configure(c)):
        module.upgrade()
        successor.upgrade()
        foundation.upgrade()
    c.execute(text("UPDATE alembic_version SET version_num = :head WHERE version_num = :parent"), dict(parent=PARENT, head=HEAD))
    assert c.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
    assert db["c"].scalar(select(func.count()).select_from(InventoryThreshold)) == 0
    assert business_snapshot(c) == before and old_sequences(c) == sequences
    assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
