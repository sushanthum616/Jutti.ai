"""Opt-in stock schema checks against an empty, migrated scratch PostgreSQL database."""

import os
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, DataError
from sqlalchemy.orm import Session

from app.models import (
    Base, Ingredient, Inventory, InventoryMovement, InventoryOperation, Order,
    Restaurant, User,
)
from app.seed import seed_demo


@pytest.fixture
def stock_db():
    raw_url = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("Requires an empty, migrated local PostgreSQL test database.")
    url = make_url(raw_url)
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")
    ):
        pytest.fail("Refusing to test outside a local restropilot_seed_test_* database.", pytrace=False)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == url.database
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == head
            assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all(
                connection.scalar(select(func.count()).select_from(table)) == 0
                for table in Base.metadata.sorted_tables
            ), "Stock tests require empty application tables."
            connection.rollback()
            transaction = connection.begin()
            try:
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    with session.begin():
                        seed_demo(session)
                restaurant = connection.scalar(select(Restaurant.id))
                user = connection.scalar(select(User.id))
                ingredient = connection.scalar(select(Ingredient.id).order_by(Ingredient.id))
                order = connection.scalar(select(Order.id).order_by(Order.id))
                other_restaurant = connection.scalar(Restaurant.__table__.insert().values(
                    name="Other synthetic restaurant", currency="USD", timezone="UTC",
                ).returning(Restaurant.id))
                other_user = connection.scalar(User.__table__.insert().values(
                    restaurant_id=other_restaurant, name="Other actor", email="other@example.test",
                    role="manager",
                ).returning(User.id))
                other_order = connection.scalar(Order.__table__.insert().values(
                    restaurant_id=other_restaurant,
                ).returning(Order.id))
                other_ingredient = connection.scalar(Ingredient.__table__.insert().values(
                    restaurant_id=other_restaurant, name="Other ingredient", unit="grams", unit_cost=0,
                ).returning(Ingredient.id))
                connection.execute(Inventory.__table__.insert().values(
                    restaurant_id=other_restaurant, ingredient_id=other_ingredient,
                ))
                yield {
                    "connection": connection, "restaurant": restaurant, "user": user,
                    "ingredient": ingredient, "order": order,
                    "other_restaurant": other_restaurant, "other_user": other_user,
                    "other_order": other_order, "other_ingredient": other_ingredient,
                }
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def operation(db, **overrides):
    values = {
        "restaurant_id": db["restaurant"], "kind": "receipt",
        "idempotency_key": uuid4(), "request_fingerprint": "a" * 64,
        "recorded_by_user_id": db["user"], "reason": "Synthetic constraint test",
    }
    values.update(overrides)
    return db["connection"].scalar(
        InventoryOperation.__table__.insert().values(**values).returning(InventoryOperation.id)
    )


def movement(db, operation_id, **overrides):
    values = {
        "restaurant_id": db["restaurant"], "operation_id": operation_id,
        "ingredient_id": db["ingredient"], "quantity_delta": Decimal("1.2500"),
        "unit": "grams", "is_opening": False,
    }
    values.update(overrides)
    return db["connection"].scalar(
        InventoryMovement.__table__.insert().values(**values).returning(InventoryMovement.id)
    )


def rejected(db, action, sqlstate, constraint=None):
    with pytest.raises((IntegrityError, DataError)) as caught:
        with db["connection"].begin_nested():
            action()
    assert caught.value.orig.sqlstate == sqlstate
    if constraint:
        assert caught.value.orig.diag.constraint_name == constraint


def test_postgresql_schema_matches_models(stock_db):
    context = MigrationContext.configure(
        stock_db["connection"], opts={"compare_type": True, "compare_server_default": True},
    )
    assert compare_metadata(context, Base.metadata) == []


def test_valid_operation_defaults_and_exact_signed_quantity(stock_db):
    db = stock_db
    operation_id = operation(db, kind="waste")
    movement_id = movement(db, operation_id, quantity_delta=Decimal("-0.0001"))
    record = db["connection"].execute(select(InventoryOperation.__table__).where(
        InventoryOperation.id == operation_id,
    )).one()
    assert record.created_at.utcoffset() is not None
    assert record.order_id is record.reverses_operation_id is None
    assert db["connection"].scalar(select(InventoryMovement.quantity_delta).where(
        InventoryMovement.id == movement_id,
    )) == Decimal("-0.0001")


@pytest.mark.parametrize("changes,constraint", [
    ({"kind": "unsupported"}, "ck_inventory_operations_kind"),
    ({"request_fingerprint": "bad"}, "ck_inventory_operations_fingerprint"),
    ({"request_fingerprint": "A" * 64}, "ck_inventory_operations_fingerprint"),
    ({"reason": " \t\n"}, "ck_inventory_operations_reason"),
    ({"kind": "reversal"}, "ck_inventory_operations_reversal_reference"),
    ({"kind": "order_consumption"}, "ck_inventory_operations_order_reference"),
])
def test_operation_checks(stock_db, changes, constraint):
    rejected(stock_db, lambda: operation(stock_db, **changes), "23514", constraint)


@pytest.mark.parametrize("field", [
    "restaurant_id", "kind", "idempotency_key", "request_fingerprint",
    "recorded_by_user_id", "reason", "created_at",
])
def test_operation_required_fields(stock_db, field):
    rejected(stock_db, lambda: operation(stock_db, **{field: None}), "23502")


@pytest.mark.parametrize("field,source,constraint", [
    ("recorded_by_user_id", "other_user", "fk_inventory_operations_restaurant_user"),
    ("order_id", "other_order", "fk_inventory_operations_restaurant_order"),
])
def test_operation_rejects_cross_restaurant_parent(stock_db, field, source, constraint):
    changes = {field: stock_db[source]}
    if field == "order_id":
        changes["kind"] = "order_consumption"
    rejected(stock_db, lambda: operation(stock_db, **changes), "23503", constraint)


def test_idempotency_is_unique_within_restaurant(stock_db):
    db = stock_db
    key = uuid4()
    operation(db, idempotency_key=key)
    rejected(db, lambda: operation(db, idempotency_key=key), "23505",
             "uq_inventory_operations_restaurant_idempotency")
    operation(db, idempotency_key=key, restaurant_id=db["other_restaurant"],
              recorded_by_user_id=db["other_user"])


def test_order_consumption_cannot_repeat_with_another_key(stock_db):
    db = stock_db
    operation(db, kind="order_consumption", order_id=db["order"])
    rejected(db, lambda: operation(db, kind="order_consumption", order_id=db["order"]),
             "23505", "uq_inventory_operations_order_consumption")
    operation(db)
    operation(db)  # The partial index must permit unrelated operations.


def test_reversal_uniqueness_and_reference_rules(stock_db):
    db = stock_db
    original = operation(db)
    operation(db, kind="reversal", reverses_operation_id=original)
    rejected(db, lambda: operation(db, kind="reversal", reverses_operation_id=original),
             "23505", "uq_inventory_operations_restaurant_reversal")
    rejected(db, lambda: operation(db, reverses_operation_id=original),
             "23514", "ck_inventory_operations_reversal_reference")
    rejected(db, lambda: operation(db, id=1000001, kind="reversal", reverses_operation_id=1000001),
             "23514", "ck_inventory_operations_not_self_reversal")
    other = operation(db, restaurant_id=db["other_restaurant"], recorded_by_user_id=db["other_user"])
    rejected(db, lambda: operation(db, kind="reversal", reverses_operation_id=other),
             "23503", "fk_inventory_operations_restaurant_reversal")


def test_non_order_operation_cannot_reference_order(stock_db):
    rejected(stock_db, lambda: operation(stock_db, order_id=stock_db["order"]),
             "23514", "ck_inventory_operations_order_reference")


@pytest.mark.parametrize("quantity,is_opening,constraint", [
    ("0", False, "ck_inventory_movements_opening_delta"),
    ("-1", True, "ck_inventory_movements_opening_delta"),
    ("NaN", False, "ck_inventory_movements_delta_range"),
])
def test_movement_quantity_checks(stock_db, quantity, is_opening, constraint):
    op_id = operation(stock_db, kind="opening" if is_opening else "receipt")
    rejected(stock_db, lambda: movement(stock_db, op_id, quantity_delta=Decimal(quantity),
                                       is_opening=is_opening), "23514", constraint)


@pytest.mark.parametrize("quantity", ["100000000", "-100000000"])
def test_numeric_overflow_rejected(stock_db, quantity):
    op_id = operation(stock_db)
    rejected(stock_db, lambda: movement(stock_db, op_id, quantity_delta=Decimal(quantity)), "22003")


def test_opening_zero_is_valid_and_only_one_opening_per_ingredient(stock_db):
    db = stock_db
    opening = operation(db, kind="opening")
    movement(db, opening, quantity_delta=0, is_opening=True)
    second = operation(db, kind="opening")
    rejected(db, lambda: movement(db, second, quantity_delta=0, is_opening=True),
             "23505", "uq_inventory_movements_opening")
    movement(db, operation(db))  # Later non-opening movement is allowed.


def test_one_movement_per_operation_ingredient(stock_db):
    op_id = operation(stock_db)
    movement(stock_db, op_id)
    rejected(stock_db, lambda: movement(stock_db, op_id),
             "23505", "uq_inventory_movements_operation_ingredient")


def test_movement_requires_same_restaurant_operation_and_ingredient(stock_db):
    db = stock_db
    other = operation(db, restaurant_id=db["other_restaurant"], recorded_by_user_id=db["other_user"])
    rejected(db, lambda: movement(db, other), "23503", "fk_inventory_movements_restaurant_operation")
    op_id = operation(db)
    rejected(db, lambda: movement(db, op_id, ingredient_id=db["other_ingredient"]),
             "23503", "fk_inventory_movements_restaurant_ingredient")


def test_movement_requires_existing_inventory_balance(stock_db):
    db = stock_db
    missing = db["connection"].scalar(Ingredient.__table__.insert().values(
        restaurant_id=db["restaurant"], name="Unknown stock", unit="grams", unit_cost=0,
    ).returning(Ingredient.id))
    op_id = operation(db)
    rejected(db, lambda: movement(db, op_id, ingredient_id=missing),
             "23503", "fk_inventory_movements_restaurant_inventory")


def test_movement_requires_explicit_opening_flag_and_nonblank_unit(stock_db):
    op_id = operation(stock_db)
    rejected(stock_db, lambda: movement(stock_db, op_id, is_opening=None), "23502")
    rejected(stock_db, lambda: movement(stock_db, op_id, unit=" \t"),
             "23514", "ck_inventory_movements_unit")


def test_history_references_restrict_deletion(stock_db):
    db = stock_db
    op_id = operation(db)
    movement(db, op_id)
    rejected(db, lambda: db["connection"].execute(delete(InventoryOperation).where(
        InventoryOperation.id == op_id,
    )), "23503", "fk_inventory_movements_restaurant_operation")
    rejected(db, lambda: db["connection"].execute(delete(Inventory).where(
        Inventory.restaurant_id == db["restaurant"], Inventory.ingredient_id == db["ingredient"],
    )), "23503", "fk_inventory_movements_restaurant_inventory")


def test_stock_schema_does_not_implicitly_mutate_current_balances(stock_db):
    db = stock_db
    before = list(db["connection"].execute(select(Inventory.__table__).order_by(Inventory.id)))
    movement(db, operation(db), quantity_delta=Decimal("2.0000"))
    assert list(db["connection"].execute(select(Inventory.__table__).order_by(Inventory.id))) == before
    # Balance/ledger consistency is a future service responsibility, not a trigger.
