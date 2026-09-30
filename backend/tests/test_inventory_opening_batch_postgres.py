"""Atomic opening batches in an empty, migrated local scratch PostgreSQL DB."""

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
from app.schemas.inventory_opening import InventoryOpeningBatchRequest, InventoryOpeningRequest
from app.seed import seed_demo
from app.services.inventory_opening import (
    InventoryOpeningError, record_inventory_opening, record_inventory_opening_batch,
)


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



def requests(db):
    with db["engine"].connect() as conn:
        saved = conn.execute(
            select(Inventory.__table__, Ingredient.unit).join(Ingredient, Ingredient.id == Inventory.ingredient_id)
            .where(Inventory.restaurant_id == db["restaurant"]).order_by(Inventory.ingredient_id)
        ).mappings().all()
    return tuple(
        db["request"] if row["ingredient_id"] == db["request"].ingredient_id else InventoryOpeningRequest(
            ingredient_id=row["ingredient_id"], idempotency_key=uuid4(),
            expected_quantity_on_hand=row["quantity_on_hand"], expected_unit=row["unit"],
            expected_updated_at=row["updated_at"], reason="Reviewed synthetic batch",
        ) for row in saved
    )


def batch(db, items, actor=None):
    with Session(db["engine"]) as session:
        return record_inventory_opening_batch(
            session, db["restaurant"], db["actor"] if actor is None else actor,
            InventoryOpeningBatchRequest(items=items),
        )


def single(db, item):
    with Session(db["engine"]) as session:
        return record_inventory_opening(session, db["restaurant"], db["actor"], item)


def counts(db):
    data = snapshot(db)
    return len(data["inventory_operations"]), len(data["inventory_movements"])


def test_batch_commits_once_and_preserves_all_existing_records(opening_db):
    db = opening_db
    items = tuple(reversed(requests(db)))
    before = snapshot(db)
    commits = []
    with Session(db["engine"]) as session:
        event.listen(session, "after_commit", lambda unused: commits.append(True))
        results = record_inventory_opening_batch(
            session, db["restaurant"], db["actor"], InventoryOpeningBatchRequest(items=items),
        )
        assert not session.in_transaction()
    assert commits == [True]
    assert tuple(result.ingredient_id for result in results) == tuple(item.ingredient_id for item in items)
    assert tuple(result.opening_quantity for result in results) == tuple(item.expected_quantity_on_hand for item in items)
    assert counts(db) == (3, 3)
    after = snapshot(db)
    for name in before.keys() - {"inventory_operations", "inventory_movements"}:
        assert after[name] == before[name]


def test_retry_and_reordered_retry_return_original_results(opening_db):
    db = opening_db
    items = requests(db)
    original = batch(db, items)
    before = snapshot(db)
    assert batch(db, items) == original
    assert batch(db, tuple(reversed(items))) == tuple(reversed(original))
    assert snapshot(db) == before


def test_mixed_existing_and_new_items_reuses_prior_opening(opening_db):
    db = opening_db
    items = requests(db)
    original = single(db, items[0])
    results = batch(db, items)
    assert results[0] == original
    assert counts(db) == (3, 3)


def test_replayed_item_after_valid_receipt_returns_original_opening(opening_db):
    db = opening_db
    items = requests(db)
    original = single(db, items[0])
    with db["engine"].begin() as conn:
        op = conn.scalar(InventoryOperation.__table__.insert().values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
            kind="receipt", idempotency_key=uuid4(), request_fingerprint="a"*64,
            reason="Synthetic later receipt",
        ).returning(InventoryOperation.id))
        conn.execute(InventoryMovement.__table__.insert().values(
            restaurant_id=db["restaurant"], operation_id=op, ingredient_id=items[0].ingredient_id,
            quantity_delta=1, unit=items[0].expected_unit, is_opening=False,
        ))
        conn.execute(update(Inventory).where(Inventory.ingredient_id == items[0].ingredient_id)
                     .values(quantity_on_hand=Inventory.quantity_on_hand+1))
    before = snapshot(db)["inventory"]
    assert batch(db, items)[0] == original
    assert snapshot(db)["inventory"] == before


@pytest.mark.parametrize("case", ["stale", "missing", "wrong_unit", "history"])
def test_later_item_failure_rolls_back_all_new_openings(opening_db, case):
    db = opening_db
    items = requests(db)
    last = items[-1]
    with db["engine"].begin() as conn:
        if case == "stale":
            conn.execute(update(Inventory).where(Inventory.ingredient_id == last.ingredient_id)
                         .values(quantity_on_hand=0))
        elif case == "missing":
            conn.execute(delete(Inventory).where(Inventory.ingredient_id == last.ingredient_id))
        elif case == "wrong_unit":
            conn.execute(update(Ingredient).where(Ingredient.id == last.ingredient_id).values(unit="kilograms"))
    if case == "history":
        single(db, last.model_copy(update={"idempotency_key": uuid4()}))
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError):
        batch(db, items)
    assert snapshot(db) == before


def test_existing_opening_survives_failed_mixed_batch(opening_db):
    db = opening_db
    items = requests(db)
    original = single(db, items[0])
    changed = items[-1].model_copy(update={"expected_quantity_on_hand": Decimal("0")})
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError, match="review_snapshot_changed"):
        batch(db, (*items[:-1], changed))
    assert snapshot(db) == before
    assert single(db, items[0]) == original


def test_conflicting_key_claim_rolls_back_earlier_claims(opening_db):
    db = opening_db
    items = requests(db)
    single(db, items[-1])
    changed = items[-1].model_copy(update={"reason": "Changed"})
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError, match="idempotency_conflict"):
        batch(db, (*items[:-1], changed))
    assert snapshot(db) == before


@pytest.mark.parametrize("point", ["second_movement", "before_commit"])
def test_injected_failure_is_atomic(opening_db, point):
    db = opening_db
    items = requests(db)
    before = snapshot(db)
    inserts = 0
    def fail_after(conn, cursor, statement, params, context, executemany):
        nonlocal inserts
        if statement.lstrip().startswith("INSERT INTO inventory_movements"):
            inserts += 1
            if inserts == 2:
                raise RuntimeError("Injected batch failure")
    def fail_commit(unused):
        raise RuntimeError("Injected batch failure")
    with Session(db["engine"]) as session:
        target, name, callback = (
            (db["engine"], "after_cursor_execute", fail_after) if point == "second_movement"
            else (session, "before_commit", fail_commit)
        )
        event.listen(target, name, callback)
        try:
            with pytest.raises(RuntimeError, match="Injected batch failure"):
                record_inventory_opening_batch(
                    session, db["restaurant"], db["actor"], InventoryOpeningBatchRequest(items=items),
                )
            assert not session.in_transaction()
        finally:
            event.remove(target, name, callback)
    assert snapshot(db) == before


@pytest.mark.parametrize("all_replays", [False, True])
def test_reconciliation_mismatch_rejects_batch_without_repair(opening_db, all_replays):
    db = opening_db
    items = requests(db)
    if all_replays:
        batch(db, items)
    else:
        single(db, items[0])
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == items[0].ingredient_id)
                     .values(quantity_on_hand=0))
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError, match="reconciliation_failed"):
        batch(db, items)
    assert snapshot(db) == before


def test_structural_reconciliation_failure_rolls_back_new_openings(opening_db):
    db = opening_db
    items = requests(db)
    original = single(db, items[0])
    with db["engine"].begin() as conn:
        conn.execute(update(Ingredient).where(Ingredient.id == items[0].ingredient_id).values(unit="kilograms"))
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError, match="reconciliation_failed"):
        batch(db, items)
    assert snapshot(db) == before


@pytest.mark.parametrize("field,value", [("is_active", False), ("role", "staff")])
def test_actor_eligibility_rechecked_for_whole_batch(opening_db, field, value):
    db = opening_db
    items = requests(db)
    batch(db, items)
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(**{field: value}))
    before = snapshot(db)
    with pytest.raises(InventoryOpeningError, match="actor_not_eligible"):
        batch(db, items)
    assert snapshot(db) == before


def test_bypassed_batch_duplicates_rejected_before_queries(opening_db):
    db = opening_db
    item = db["request"]
    invalid = InventoryOpeningBatchRequest.model_construct(items=(item,item))
    calls = []
    def capture(*args): calls.append(True)
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        with Session(db["engine"]) as session, pytest.raises(ValidationError):
            record_inventory_opening_batch(session, db["restaurant"], db["actor"], invalid)
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
    assert not calls


def test_key_claims_then_all_ingredients_then_balances_are_sorted(opening_db, monkeypatch):
    import app.services.inventory_opening as service
    db = opening_db
    items = tuple(reversed(requests(db)))
    observed = []
    for name, label, argument in [
        ("claim_opening_operation", "key", None),
        ("lock_opening_ingredient", "ingredient", 1),
        ("lock_opening_balances", "balance", 1),
    ]:
        original = getattr(service, name)
        def wrapper(*args, _fn=original, _label=label, _arg=argument, **kwargs):
            observed.append((_label, kwargs["idempotency_key"].int if _arg is None else args[_arg]))
            return _fn(*args, **kwargs)
        monkeypatch.setattr(service, name, wrapper)
    batch(db, items)
    assert observed == (
        [("key", key) for key in sorted(item.idempotency_key.int for item in items)] +
        [("ingredient", key) for key in sorted(item.ingredient_id for item in items)] +
        [("balance", key) for key in sorted(item.ingredient_id for item in items)]
    )


@pytest.mark.parametrize("race", ["same_reversed", "different_keys", "crossed_keys", "single_same", "single_different"])
def test_overlapping_batch_and_single_calls_do_not_deadlock_or_partially_open(opening_db, race):
    db = opening_db
    items = requests(db)
    barrier = Barrier(2, timeout=5)
    other = tuple(reversed(items))
    if race == "different_keys":
        other = tuple(item.model_copy(update={"idempotency_key": uuid4()}) for item in reversed(items))
    elif race == "crossed_keys":
        other = (
            items[0].model_copy(update={"idempotency_key": items[1].idempotency_key}),
            items[1].model_copy(update={"idempotency_key": items[0].idempotency_key}),
            items[2],
        )
    single_item = items[1]
    if race == "single_different":
        single_item = single_item.model_copy(update={"idempotency_key": uuid4()})
    def attempt(is_first):
        barrier.wait()
        try:
            if not is_first and race.startswith("single"):
                return (single(db, single_item),)
            return batch(db, items if is_first else other)
        except InventoryOpeningError as exc:
            return exc.code
    before = snapshot(db)["inventory"]
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt, flag) for flag in [True, False]]
        outcomes = [future.result(timeout=20) for future in futures]
    successes = [value for value in outcomes if not isinstance(value, str)]
    errors = [value for value in outcomes if isinstance(value, str)]
    if race in {"same_reversed", "single_same"}:
        assert len(successes) == 2 and not errors
        if race == "same_reversed":
            assert successes[0] == tuple(reversed(successes[1]))
        assert counts(db) == (3,3)
    else:
        assert len(successes) == len(errors) == 1
        assert errors[0] in {"stock_history_already_exists", "idempotency_conflict"}
        expected = len(successes[0])
        assert counts(db) == (expected,expected)
    assert snapshot(db)["inventory"] == before


def test_zero_opening_in_batch_preserves_saved_timestamp(opening_db):
    db = opening_db
    items = requests(db)
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == items[-1].ingredient_id)
                     .values(quantity_on_hand=0, updated_at=items[-1].expected_updated_at))
    items = (*items[:-1],items[-1].model_copy(update={"expected_quantity_on_hand": Decimal("0")}))
    before = snapshot(db)["inventory"]
    assert batch(db, items)[-1].opening_quantity == 0
    assert snapshot(db)["inventory"] == before
