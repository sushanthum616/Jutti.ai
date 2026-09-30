"""Non-order reversal transactions against a guarded local scratch PostgreSQL DB."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Context, Decimal, Inexact, localcontext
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


from app.schemas.inventory_receipt import InventoryReceiptRequest
from app.services.inventory_receipt import InventoryReceiptError, record_inventory_receipt
from app.services.inventory_reconciliation import reconcile_inventory

from app.models import Order
from app.schemas.inventory_reversal import InventoryReversalRequest
from app.schemas.inventory_waste import InventoryWasteRequest
from app.schemas.inventory_adjustment import InventoryAdjustmentRequest
from app.services.inventory_reversal import InventoryReversalError, record_inventory_reversal
from app.services.inventory_waste import record_inventory_waste
from app.services.inventory_adjustment import record_inventory_adjustment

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


def source_operation(db, kind="receipt", quantity=Decimal("1.25"), key=None):
    schema, service = {
        "receipt": (InventoryReceiptRequest, record_inventory_receipt),
        "waste": (InventoryWasteRequest, record_inventory_waste),
        "adjustment": (InventoryAdjustmentRequest, record_inventory_adjustment),
    }[kind]
    values = dict(ingredient_id=db["request"].ingredient_id, idempotency_key=key or uuid4(),
                  unit=db["request"].expected_unit, reason="Reviewed synthetic original")
    values["quantity_delta" if kind == "adjustment" else "quantity"] = quantity
    with Session(db["engine"]) as session:
        return service(session, db["restaurant"], db["actor"], schema(**values))


@pytest.fixture
def initialized(opening_db):
    db = opening_db
    with Session(db["engine"]) as session:
        db["opening"] = record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])
    db["original"] = source_operation(db)
    db["key"] = uuid4()
    return db


def reversal_input(db, **changes):
    return InventoryReversalRequest(
        original_operation_id=db["original"].operation_id,
        idempotency_key=db["key"], reason="Reviewed physical stock correction",
    ).model_copy(update=changes)


def reverse(db, request=None, actor=None, restaurant=None):
    with Session(db["engine"]) as session:
        return record_inventory_reversal(
            session, db["restaurant"] if restaurant is None else restaurant,
            db["actor"] if actor is None else actor, request or reversal_input(db),
        )


def stock(db):
    with db["engine"].connect() as conn:
        return conn.execute(select(Inventory.__table__).where(
            Inventory.ingredient_id == db["request"].ingredient_id,
        )).mappings().one()


def rejects(db, code, action):
    before = snapshot(db)
    with pytest.raises(InventoryReversalError) as caught:
        action()
    assert caught.value.code == code
    assert snapshot(db) == before


@pytest.mark.parametrize("kind,delta", [
    ("receipt", Decimal("1.25")), ("waste", Decimal("-1.25")),
    ("adjustment", Decimal("1.25")), ("adjustment", Decimal("-1.25")),
])
def test_complete_reversal_preserves_original_records_and_commits_once(initialized, kind, delta):
    db = initialized
    if kind != "receipt":
        db["original"] = source_operation(db, kind, delta.copy_abs() if kind == "waste" else delta)
    before = snapshot(db)
    old_stock = stock(db)
    commits = []
    with Session(db["engine"]) as session:
        event.listen(session, "after_commit", lambda unused: commits.append(True))
        result = record_inventory_reversal(session, db["restaurant"], db["actor"], reversal_input(db))
        assert not session.in_transaction()
    assert commits == [True]
    assert result.quantity_delta == delta.copy_negate()
    assert result.original_operation_id == db["original"].operation_id
    assert result.created_at.utcoffset() is not None
    new_stock = stock(db)
    assert new_stock["quantity_on_hand"] == old_stock["quantity_on_hand"] - delta
    assert new_stock["updated_at"] > old_stock["updated_at"]
    after = snapshot(db)
    for name in before.keys() - {"inventory", "inventory_operations", "inventory_movements"}:
        assert before[name] == after[name]
    for name in ["inventory_operations", "inventory_movements"]:
        assert all(row in after[name] for row in before[name])
        assert len(after[name]) == len(before[name]) + 1
    assert [r for r in before["inventory"] if r.id != old_stock["id"]] == [
        r for r in after["inventory"] if r.id != old_stock["id"]
    ]
    with db["engine"].connect() as conn:
        op = conn.execute(select(InventoryOperation.__table__).where(
            InventoryOperation.id == result.operation_id,
        )).mappings().one()
        movement = conn.execute(select(InventoryMovement.__table__).where(
            InventoryMovement.id == result.movement_id,
        )).mappings().one()
    assert op["kind"] == "reversal" and op["order_id"] is None
    assert op["reverses_operation_id"] == result.original_operation_id
    assert op["recorded_by_user_id"] == db["actor"]
    assert movement["is_opening"] is False and movement["quantity_delta"] == delta.copy_negate()
    with Session(db["engine"]) as session:
        assert reconcile_inventory(session, db["restaurant"], result.ingredient_id).status == "reconciled"


def test_valid_retry_after_later_stock_change_returns_original(initialized):
    db = initialized
    first = reverse(db)
    source_operation(db, "waste")
    before = snapshot(db)
    assert reverse(db) == first
    assert snapshot(db) == before


def test_different_key_cannot_reverse_twice(initialized):
    db = initialized
    reverse(db)
    rejects(db, "already_reversed", lambda: reverse(db, reversal_input(db, idempotency_key=uuid4())))


@pytest.mark.parametrize("field", ["reason", "original_operation_id"])
def test_changed_retry_content_conflicts(initialized, field):
    db = initialized
    reverse(db)
    value = "Changed reason" if field == "reason" else source_operation(db).operation_id
    rejects(db, "idempotency_conflict", lambda: reverse(db, reversal_input(db, **{field: value})))


@pytest.mark.parametrize("key_from", ["opening", "original"])
def test_existing_other_kind_key_conflicts(initialized, key_from):
    db = initialized
    with db["engine"].connect() as conn:
        key = conn.scalar(select(InventoryOperation.idempotency_key).where(
            InventoryOperation.id == db[key_from].operation_id,
        ))
    rejects(db, "idempotency_conflict", lambda: reverse(db, reversal_input(db, idempotency_key=key)))


@pytest.mark.parametrize("target", ["opening", "reversal", "order_consumption"])
def test_ineligible_original_kind_rejected(initialized, target):
    db = initialized
    if target == "opening":
        original_id = db["opening"].operation_id
    elif target == "reversal":
        original_id = reverse(db).operation_id
    else:
        with db["engine"].begin() as conn:
            order_id = conn.scalar(select(Order.id))
            original_id = conn.scalar(InventoryOperation.__table__.insert().values(
                restaurant_id=db["restaurant"], kind="order_consumption", order_id=order_id,
                idempotency_key=uuid4(), request_fingerprint="a"*64,
                recorded_by_user_id=db["actor"], reason="Synthetic excluded order operation",
            ).returning(InventoryOperation.id))
    rejects(db, "original_operation_not_eligible", lambda: reverse(
        db, reversal_input(db, original_operation_id=original_id),
    ))


def test_missing_original_rejected(initialized):
    db = initialized
    rejects(db, "original_operation_not_found", lambda: reverse(
        db, reversal_input(db, original_operation_id=2147483647),
    ))


def test_other_restaurant_original_is_not_exposed(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        rest = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        actor = conn.scalar(User.__table__.insert().values(
            restaurant_id=rest, name="Other manager", email="other@example.test", role="manager", is_active=True,
        ).returning(User.id))
        original_id = conn.scalar(InventoryOperation.__table__.insert().values(
            restaurant_id=rest, kind="receipt", idempotency_key=uuid4(), request_fingerprint="a"*64,
            recorded_by_user_id=actor, reason="Other original",
        ).returning(InventoryOperation.id))
    rejects(db, "original_operation_not_found", lambda: reverse(
        db, reversal_input(db, original_operation_id=original_id),
    ))


@pytest.mark.parametrize("corruption", ["missing", "extra", "wrong_sign"])
def test_inconsistent_original_movements_rejected(initialized, corruption):
    db = initialized
    with db["engine"].begin() as conn:
        if corruption == "missing":
            conn.execute(delete(InventoryMovement).where(InventoryMovement.id == db["original"].movement_id))
        elif corruption == "wrong_sign":
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == db["original"].movement_id)
                         .values(quantity_delta=-1))
        else:
            ingredient = conn.scalar(select(Inventory.ingredient_id).where(
                Inventory.ingredient_id != db["request"].ingredient_id,
            ))
            conn.execute(InventoryMovement.__table__.insert().values(
                restaurant_id=db["restaurant"], operation_id=db["original"].operation_id,
                ingredient_id=ingredient, quantity_delta=1, unit="grams", is_opening=False,
            ))
    rejects(db, "original_history_inconsistent", lambda: reverse(db))


@pytest.mark.parametrize("corruption", ["missing", "extra", "delta"])
def test_inconsistent_reversal_retry_evidence_rejected(initialized, corruption):
    db = initialized
    result = reverse(db)
    with db["engine"].begin() as conn:
        if corruption == "missing":
            conn.execute(delete(InventoryMovement).where(InventoryMovement.id == result.movement_id))
        elif corruption == "delta":
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == result.movement_id)
                         .values(quantity_delta=-1))
        else:
            ingredient = conn.scalar(select(Inventory.ingredient_id).where(
                Inventory.ingredient_id != db["request"].ingredient_id,
            ))
            conn.execute(InventoryMovement.__table__.insert().values(
                restaurant_id=db["restaurant"], operation_id=result.operation_id,
                ingredient_id=ingredient, quantity_delta=-1, unit="grams", is_opening=False,
            ))
    rejects(db, "reversal_history_inconsistent", lambda: reverse(db))


@pytest.mark.parametrize("retry", [False, True])
@pytest.mark.parametrize("changes", [{"is_active": False}, {"role": "staff"}])
def test_actor_eligibility_required_on_new_and_retry(initialized, retry, changes):
    db = initialized
    if retry: reverse(db)
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(**changes))
    rejects(db, "actor_not_eligible", lambda: reverse(db))


@pytest.mark.parametrize("field", ["actor", "restaurant"])
def test_missing_actor_or_wrong_context_rejected(initialized, field):
    rejects(initialized, "actor_not_eligible", lambda: reverse(initialized, **{field: 2147483647}))


def test_owner_can_reverse(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(role="owner"))
    assert reverse(db).quantity_delta == Decimal("-1.25")


def test_changed_actor_on_same_key_conflicts(initialized):
    db = initialized
    reverse(db)
    with db["engine"].begin() as conn:
        actor = conn.scalar(User.__table__.insert().values(
            restaurant_id=db["restaurant"], name="Other", email="other@example.test",
            role="manager", is_active=True,
        ).returning(User.id))
    rejects(db, "idempotency_conflict", lambda: reverse(db, actor=actor))


@pytest.mark.parametrize("retry", [False, True])
def test_current_discrepancy_rejects_without_repair(initialized, retry):
    db = initialized
    if retry: reverse(db)
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=0))
    rejects(db, "reconciliation_failed", lambda: reverse(db))


def test_changed_canonical_unit_rejected(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        conn.execute(update(Ingredient).where(Ingredient.id == db["request"].ingredient_id).values(unit="kg"))
    rejects(db, "unit_mismatch", lambda: reverse(db))


def test_cross_restaurant_balance_is_not_hidden(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        other = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        conn.execute(Inventory.__table__.insert().values(
            restaurant_id=other, ingredient_id=db["request"].ingredient_id, quantity_on_hand=1,
        ))
    rejects(db, "stock_ownership_inconsistent", lambda: reverse(db))


def test_receipt_reversal_rejects_insufficient_stock(initialized):
    db = initialized
    source_operation(db, "waste", stock(db)["quantity_on_hand"])
    rejects(db, "insufficient_stock", lambda: reverse(db))


def test_waste_reversal_rejects_overflow(initialized):
    db = initialized
    db["original"] = source_operation(db, "waste")
    source_operation(db, "receipt", Decimal("99999999.9999") - stock(db)["quantity_on_hand"])
    rejects(db, "balance_out_of_range", lambda: reverse(db))


def test_exact_maximum_inverse_and_zero_balance_under_low_precision(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=0, updated_at=db["request"].expected_updated_at))
    with Session(db["engine"]) as session:
        record_inventory_opening(session, db["restaurant"], db["actor"],
                                 db["request"].model_copy(update={"expected_quantity_on_hand": Decimal("0")}))
    maximum = Decimal("99999999.9999")
    db["original"] = source_operation(db, quantity=maximum)
    db["key"] = uuid4()
    with localcontext() as context:
        context.prec = 6
        context.traps[Inexact] = True
        result = reverse(db)
        assert result.quantity_delta == maximum.copy_negate()
        assert reverse(db) == result
    assert stock(db)["quantity_on_hand"] == Decimal("0")


@pytest.mark.parametrize("point", ["after_movement", "after_balance", "before_commit"])
def test_failure_rolls_back_whole_reversal(initialized, point):
    db = initialized
    before = snapshot(db)
    def fail_after(conn, cursor, statement, params, context, many):
        expected = "INSERT INTO inventory_movements" if point == "after_movement" else "UPDATE inventory "
        if statement.lstrip().startswith(expected): raise RuntimeError("Injected reversal failure")
    def fail_commit(unused): raise RuntimeError("Injected reversal failure")
    with Session(db["engine"]) as session:
        target, name, callback = (
            (session, "before_commit", fail_commit) if point == "before_commit"
            else (db["engine"], "after_cursor_execute", fail_after)
        )
        event.listen(target, name, callback)
        try:
            with pytest.raises(RuntimeError, match="Injected reversal failure"):
                record_inventory_reversal(session, db["restaurant"], db["actor"], reversal_input(db))
            assert not session.in_transaction()
        finally:
            event.remove(target, name, callback)
    assert snapshot(db) == before
    # Failed attempts must not reserve either retry or original-reversal uniqueness.
    assert reverse(db).original_operation_id == db["original"].operation_id


def test_post_write_reconciliation_failure_rolls_back(initialized, monkeypatch):
    import app.services.inventory_reversal as service
    db = initialized
    original = service.update_reversal_balance
    def bad_update(session, balance_id, quantity):
        return original(session, balance_id, quantity + Decimal("1"))
    monkeypatch.setattr(service, "update_reversal_balance", bad_update)
    rejects(db, "reconciliation_failed", lambda: reverse(db))


@pytest.mark.parametrize("pending", [False, True])
def test_existing_transaction_or_pending_work_not_committed(initialized, pending):
    db = initialized
    before = snapshot(db)
    with Session(db["engine"]) as session:
        if pending: session.add(Restaurant(name="Pending", currency="USD", timezone="UTC"))
        else: session.begin()
        with pytest.raises(InventoryReversalError, match="fresh_session_required"):
            record_inventory_reversal(session, db["restaurant"], db["actor"], reversal_input(db))
        session.rollback()
    assert snapshot(db) == before


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ"])
def test_unsupported_isolation_rejected(initialized, isolation):
    db = initialized
    before = snapshot(db)
    with Session(db["engine"].execution_options(isolation_level=isolation)) as session:
        with pytest.raises(InventoryReversalError, match="read_committed_transaction_required"):
            record_inventory_reversal(session, db["restaurant"], db["actor"], reversal_input(db))
    assert snapshot(db) == before


def test_external_connection_transaction_not_committed(initialized):
    db = initialized
    before = snapshot(db)
    with db["engine"].connect() as conn, conn.begin():
        with Session(conn) as session:
            with pytest.raises(InventoryReversalError, match="engine_bound_session_required"):
                record_inventory_reversal(session, db["restaurant"], db["actor"], reversal_input(db))
        assert conn.in_transaction()
    assert snapshot(db) == before


def test_invalid_bypassed_request_rejected_before_queries(initialized):
    db = initialized
    calls = []
    def capture(*args): calls.append(True)
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        with pytest.raises(ValidationError):
            reverse(db, reversal_input(db, original_operation_id=True))
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
    assert not calls


@pytest.mark.parametrize("race", [
    "same_key", "different_keys", "changed_reason", "different_original_same_key", "different_originals",
])
def test_concurrent_reversals_do_not_duplicate_or_deadlock(initialized, race):
    db = initialized
    first = reversal_input(db)
    other = first
    if race == "different_keys":
        other = reversal_input(db, idempotency_key=uuid4())
    elif race == "changed_reason":
        other = reversal_input(db, reason="Changed")
    elif race.startswith("different_original"):
        second = source_operation(db)
        other = reversal_input(db, original_operation_id=second.operation_id,
                               idempotency_key=uuid4() if race == "different_originals" else first.idempotency_key)
    before = stock(db)["quantity_on_hand"]
    before_count = len(snapshot(db)["inventory_operations"])
    barrier = Barrier(2, timeout=5)
    def attempt(value):
        barrier.wait()
        try: return reverse(db, value)
        except InventoryReversalError as error: return error.code
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt, value) for value in [first, other]]
        outcomes = [future.result(timeout=20) for future in futures]
    successes = [r for r in outcomes if not isinstance(r, str)]
    errors = [r for r in outcomes if isinstance(r, str)]
    if race == "same_key":
        assert len(successes) == 2 and successes[0] == successes[1] and not errors
    elif race == "different_originals":
        assert len(successes) == 2 and not errors
    else:
        assert len(successes) == 1
        assert errors == ["already_reversed" if race == "different_keys" else "idempotency_conflict"]
    unique = {r.operation_id: r.quantity_delta for r in successes}
    assert stock(db)["quantity_on_hand"] == before + sum(unique.values())
    state = snapshot(db)
    assert len(state["inventory_operations"]) == len(state["inventory_movements"]) == before_count + len(unique)
    with Session(db["engine"]) as session:
        assert reconcile_inventory(session, db["restaurant"], db["request"].ingredient_id).status == "reconciled"


@pytest.mark.parametrize("other_kind", ["receipt", "waste", "original_retry"])
def test_concurrent_stock_writer_or_original_retry_has_no_lost_update(initialized, other_kind):
    db = initialized
    with db["engine"].connect() as conn:
        original_key = conn.scalar(select(InventoryOperation.idempotency_key).where(
            InventoryOperation.id == db["original"].operation_id,
        ))
    before = stock(db)["quantity_on_hand"]
    barrier = Barrier(2, timeout=5)
    def other():
        barrier.wait()
        if other_kind == "original_retry":
            return source_operation(db, key=original_key)
        return source_operation(db, other_kind, Decimal("2"))
    def reversal():
        barrier.wait()
        return reverse(db)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(other), executor.submit(reversal)]
        results = [future.result(timeout=20) for future in futures]
    expected = before - Decimal("1.25") + {
        "receipt": Decimal("2"), "waste": Decimal("-2"), "original_retry": Decimal("0"),
    }[other_kind]
    assert stock(db)["quantity_on_hand"] == expected
    assert results[1].original_operation_id == db["original"].operation_id
    if other_kind == "original_retry": assert results[0] == db["original"]
    with Session(db["engine"]) as session:
        assert reconcile_inventory(session, db["restaurant"], db["request"].ingredient_id).status == "reconciled"
