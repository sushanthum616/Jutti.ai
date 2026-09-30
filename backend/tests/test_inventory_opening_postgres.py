"""Opening transactions against an empty, migrated local scratch PostgreSQL DB."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import os
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import create_engine, delete, event, func, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import Base, Ingredient, Inventory, InventoryMovement, InventoryOperation, Restaurant, User
from app.schemas.inventory_opening import InventoryOpeningRequest
from app.seed import seed_demo
from app.services.inventory_opening import InventoryOpeningError, record_inventory_opening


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


def record(db, request=None, actor=None, restaurant=None):
    with Session(db["engine"]) as session:
        return record_inventory_opening(
            session, db["restaurant"] if restaurant is None else restaurant,
            db["actor"] if actor is None else actor, request or db["request"],
        )


def rejects_unchanged(db, code, action):
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError) as caught:
        action()
    assert caught.value.code == code
    assert snapshot(db) == before


def test_records_one_opening_without_changing_existing_records(opening_db):
    db = opening_db
    before = snapshot(db)
    result = record(db)
    after = snapshot(db)
    for name in before.keys() - {"inventory_operations", "inventory_movements"}:
        assert after[name] == before[name]
    assert len(after["inventory_operations"]) == len(after["inventory_movements"]) == 1
    assert result.opening_quantity == db["request"].expected_quantity_on_hand
    assert result.unit == db["request"].expected_unit
    assert result.created_at.utcoffset() is not None
    with db["engine"].connect() as conn:
        operation = conn.execute(select(InventoryOperation.__table__)).mappings().one()
        movement = conn.execute(select(InventoryMovement.__table__)).mappings().one()
        assert operation["kind"] == "opening"
        assert operation["recorded_by_user_id"] == db["actor"]
        assert operation["order_id"] is operation["reverses_operation_id"] is None
        assert movement["is_opening"] is True
        assert movement["operation_id"] == result.operation_id
        assert movement["id"] == result.movement_id


def test_zero_opening_is_explicit_and_preserves_timestamp(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(
            Inventory.ingredient_id == db["request"].ingredient_id,
        ).values(quantity_on_hand=0, updated_at=db["request"].expected_updated_at))
    request = db["request"].model_copy(update={"expected_quantity_on_hand": Decimal("0")})
    before = snapshot(db)["inventory"]
    assert record(db, request).opening_quantity == 0
    assert snapshot(db)["inventory"] == before


def test_same_key_returns_original_result_and_does_not_duplicate(opening_db):
    first = record(opening_db)
    before = snapshot(opening_db)
    assert record(opening_db) == first
    assert snapshot(opening_db) == before


@pytest.mark.parametrize("field,value", [
    ("reason", "Changed reason"), ("expected_quantity_on_hand", Decimal("1")),
    ("expected_unit", "kilograms"),
])
def test_same_key_changed_payload_conflicts(opening_db, field, value):
    db = opening_db
    record(db)
    changed = db["request"].model_copy(update={field: value})
    rejects_unchanged(db, "idempotency_conflict", lambda: record(db, changed))


def test_same_key_changed_actor_conflicts(opening_db):
    db = opening_db
    record(db)
    with db["engine"].begin() as conn:
        actor = conn.scalar(User.__table__.insert().values(
            restaurant_id=db["restaurant"], name="Another manager", email="second@example.test",
            role="manager",
        ).returning(User.id))
    rejects_unchanged(db, "idempotency_conflict", lambda: record(db, actor=actor))


def test_new_key_cannot_open_same_balance_twice(opening_db):
    db = opening_db
    record(db)
    changed = db["request"].model_copy(update={"idempotency_key": uuid4()})
    rejects_unchanged(db, "stock_history_already_exists", lambda: record(db, changed))


@pytest.mark.parametrize("field", ["quantity", "unit", "timestamp"])
def test_changed_review_snapshot_rolls_back_operation_claim(opening_db, field):
    db = opening_db
    with db["engine"].begin() as conn:
        if field == "unit":
            conn.execute(update(Ingredient).where(Ingredient.id == db["request"].ingredient_id)
                         .values(unit="kilograms"))
        else:
            values = {"quantity_on_hand": Decimal("2")} if field == "quantity" else {
                "updated_at": db["request"].expected_updated_at + timedelta(seconds=1),
            }
            conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                         .values(**values))
    rejects_unchanged(db, "review_snapshot_changed", lambda: record(db))


def test_missing_stock_stays_unknown(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(delete(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id))
    rejects_unchanged(db, "unknown_stock", lambda: record(db))


@pytest.mark.parametrize("changes", [{"is_active": False}, {"role": "staff"}, {"role": "Manager"}])
def test_ineligible_actor_is_rejected_before_writes(opening_db, changes):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(**changes))
    rejects_unchanged(db, "actor_not_eligible", lambda: record(db))


def test_actor_eligibility_is_rechecked_on_retry(opening_db):
    db = opening_db
    record(db)
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(is_active=False))
    rejects_unchanged(db, "actor_not_eligible", lambda: record(db))


def test_owner_is_eligible(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(role="owner"))
    assert record(db).operation_id


def test_inactive_ingredient_still_allows_auditing_known_stock(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(update(Ingredient).where(Ingredient.id == db["request"].ingredient_id).values(is_active=False))
    assert record(db).opening_quantity == db["request"].expected_quantity_on_hand


def test_wrong_restaurant_context_and_missing_actor_rejected(opening_db):
    db = opening_db
    rejects_unchanged(db, "actor_not_eligible", lambda: record(db, restaurant=2147483647))
    rejects_unchanged(db, "actor_not_eligible", lambda: record(db, actor=2147483647))


def test_cross_restaurant_inventory_row_is_not_hidden(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        other = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        conn.execute(Inventory.__table__.insert().values(
            restaurant_id=other, ingredient_id=db["request"].ingredient_id, quantity_on_hand=3,
        ))
    rejects_unchanged(db, "stock_ownership_inconsistent", lambda: record(db))


def test_cross_restaurant_or_missing_ingredient_rejected(opening_db):
    db = opening_db
    missing = db["request"].model_copy(update={"ingredient_id": 2147483647})
    rejects_unchanged(db, "ingredient_not_found", lambda: record(db, missing))
    with db["engine"].begin() as conn:
        other = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        conn.execute(update(Ingredient).where(Ingredient.id == db["request"].ingredient_id)
                     .values(restaurant_id=other))
    rejects_unchanged(db, "ingredient_not_found", lambda: record(db))


def test_existing_nonopening_history_is_not_repaired(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        operation_id = conn.scalar(InventoryOperation.__table__.insert().values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"], kind="receipt",
            idempotency_key=uuid4(), request_fingerprint="a" * 64, reason="Synthetic existing history",
        ).returning(InventoryOperation.id))
        conn.execute(InventoryMovement.__table__.insert().values(
            restaurant_id=db["restaurant"], operation_id=operation_id,
            ingredient_id=db["request"].ingredient_id, quantity_delta=1, unit="grams", is_opening=False,
        ))
    rejects_unchanged(db, "stock_history_already_exists", lambda: record(db))


def test_retry_returns_original_opening_even_after_later_stock_changes(opening_db):
    db = opening_db
    first = record(db)
    # Synthetic later valid receipt: balance and movement change atomically.
    with db["engine"].begin() as conn:
        operation_id = conn.scalar(InventoryOperation.__table__.insert().values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"], kind="receipt",
            idempotency_key=uuid4(), request_fingerprint="b" * 64, reason="Later synthetic receipt",
        ).returning(InventoryOperation.id))
        conn.execute(InventoryMovement.__table__.insert().values(
            restaurant_id=db["restaurant"], operation_id=operation_id,
            ingredient_id=db["request"].ingredient_id, quantity_delta=1, unit="grams", is_opening=False,
        ))
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=db["request"].expected_quantity_on_hand + 1))
    before = snapshot(db)
    assert record(db) == first
    assert snapshot(db) == before


@pytest.mark.parametrize("corruption", ["quantity", "missing_movement", "extra_movement"])
def test_retry_rejects_inconsistent_saved_opening(opening_db, corruption):
    db = opening_db
    result = record(db)
    with db["engine"].begin() as conn:
        if corruption == "quantity":
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == result.movement_id)
                         .values(quantity_delta=1))
        elif corruption == "missing_movement":
            conn.execute(delete(InventoryMovement).where(InventoryMovement.id == result.movement_id))
        else:
            other_ingredient = conn.scalar(select(Inventory.ingredient_id).where(
                Inventory.ingredient_id != db["request"].ingredient_id,
            ))
            conn.execute(InventoryMovement.__table__.insert().values(
                restaurant_id=db["restaurant"], operation_id=result.operation_id,
                ingredient_id=other_ingredient, quantity_delta=1, unit="grams", is_opening=True,
            ))
    rejects_unchanged(db, "opening_history_inconsistent", lambda: record(db))


@pytest.mark.parametrize("point", ["after_movement", "before_commit"])
def test_failure_rolls_back_both_records_and_preserves_balances(opening_db, point):
    db = opening_db
    before = snapshot(db)

    def fail_after(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().startswith("INSERT INTO inventory_movements"):
            raise RuntimeError("Injected opening failure")

    def fail_commit(session):
        raise RuntimeError("Injected opening failure")

    with Session(db["engine"]) as session:
        target, event_name, callback = (
            (db["engine"], "after_cursor_execute", fail_after) if point == "after_movement"
            else (session, "before_commit", fail_commit)
        )
        event.listen(target, event_name, callback)
        try:
            with pytest.raises(RuntimeError, match="Injected opening failure"):
                record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])
            assert not session.in_transaction()
        finally:
            event.remove(target, event_name, callback)
    assert snapshot(db) == before


@pytest.mark.parametrize("pending", [False, True])
def test_service_refuses_existing_transaction_or_pending_work(opening_db, pending):
    db = opening_db
    with Session(db["engine"]) as session:
        if pending:
            session.add(Restaurant(name="Unrelated pending", currency="USD", timezone="UTC"))
        else:
            session.begin()
        with pytest.raises(InventoryOpeningError, match="fresh_session_required"):
            record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])
        session.rollback()
    assert snapshot(db)["inventory_operations"] == []


def test_invalid_constructed_input_is_revalidated_before_transaction(opening_db):
    db = opening_db
    invalid = db["request"].model_copy(update={"expected_quantity_on_hand": Decimal("-1")})
    before = snapshot(db)
    with pytest.raises(ValidationError):
        record(db, invalid)
    assert snapshot(db) == before


@pytest.mark.parametrize("race", ["same_key", "different_keys", "conflicting_payload"])
def test_concurrent_openings_never_duplicate_history(opening_db, race):
    db = opening_db
    request = db["request"]
    other = request if race == "same_key" else request.model_copy(update={
        "idempotency_key": uuid4(),
    } if race == "different_keys" else {"reason": "Conflicting review"})
    barrier = Barrier(2, timeout=5)

    def attempt(value):
        barrier.wait()
        try:
            return record(db, value)
        except InventoryOpeningError as exc:
            return exc.code

    before = snapshot(db)["inventory"]
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt, value) for value in (request, other)]
        outcomes = [future.result(timeout=15) for future in futures]
    successes = [outcome for outcome in outcomes if not isinstance(outcome, str)]
    errors = [outcome for outcome in outcomes if isinstance(outcome, str)]
    if race == "same_key":
        assert successes[0] == successes[1]
        assert not errors
    else:
        assert len(successes) == 1
        assert errors == ["stock_history_already_exists" if race == "different_keys" else "idempotency_conflict"]
    after = snapshot(db)
    assert len(after["inventory_operations"]) == len(after["inventory_movements"]) == 1
    assert after["inventory"] == before


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ"])
def test_unsupported_transaction_configuration_is_rejected(opening_db, isolation):
    db = opening_db
    before = snapshot(db)
    engine = db["engine"].execution_options(isolation_level=isolation)
    with Session(engine) as session:
        with pytest.raises(InventoryOpeningError, match="read_committed_transaction_required"):
            record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])
    assert snapshot(db) == before


def test_external_connection_transaction_is_not_committed(opening_db):
    db = opening_db
    with db["engine"].connect() as connection, connection.begin():
        with Session(connection) as session:
            with pytest.raises(InventoryOpeningError, match="engine_bound_session_required"):
                record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])
        assert connection.in_transaction()
    assert snapshot(db)["inventory_operations"] == []
