"""Signed adjustment transactions against a guarded local scratch PostgreSQL DB."""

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


from app.schemas.inventory_adjustment import InventoryAdjustmentRequest
from app.services.inventory_adjustment import InventoryAdjustmentError, record_inventory_adjustment
from app.services.inventory_reconciliation import reconcile_inventory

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


def adjust(db, request=None, actor=None, restaurant=None):
    value = request or InventoryAdjustmentRequest(
        ingredient_id=db["request"].ingredient_id, idempotency_key=db["adjustment_key"],
        quantity_delta="1.2500", unit=db["request"].expected_unit, reason="Counted synthetic adjustment",
    )
    with Session(db["engine"]) as session:
        return record_inventory_adjustment(
            session, db["restaurant"] if restaurant is None else restaurant,
            db["actor"] if actor is None else actor, value,
        )


@pytest.fixture
def initialized(opening_db):
    db = opening_db
    with Session(db["engine"]) as session:
        record_inventory_opening(session, db["restaurant"], db["actor"], db["request"])
    db["adjustment_key"] = uuid4()
    return db


def adjustment_input(db, **changes):
    return InventoryAdjustmentRequest(
        ingredient_id=db["request"].ingredient_id,
        idempotency_key=db["adjustment_key"], quantity_delta="1.2500",
        unit=db["request"].expected_unit, reason="Counted synthetic adjustment",
    ).model_copy(update=changes)


def rejects(db, code, action):
    before = snapshot(db)
    with pytest.raises(InventoryAdjustmentError) as caught:
        action()
    assert caught.value.code == code
    assert snapshot(db) == before


def current_stock(db):
    with db["engine"].connect() as conn:
        return conn.execute(select(Inventory.__table__).where(
            Inventory.ingredient_id == db["request"].ingredient_id,
        )).mappings().one()


@pytest.mark.parametrize("delta", [Decimal("1.25"), Decimal("-1.25")])
def test_adjustment_updates_exactly_one_balance_and_commits_once(initialized, delta):
    db = initialized
    before = snapshot(db)
    stock = current_stock(db)
    commits = []
    with Session(db["engine"]) as session:
        event.listen(session, "after_commit", lambda unused: commits.append(True))
        result = record_inventory_adjustment(session, db["restaurant"], db["actor"], adjustment_input(db, quantity_delta=delta))
        assert not session.in_transaction()
    assert commits == [True]
    after = snapshot(db)
    for name in before.keys() - {"inventory", "inventory_operations", "inventory_movements"}:
        assert after[name] == before[name]
    assert [row for row in after["inventory"] if row.id != stock["id"]] == [
        row for row in before["inventory"] if row.id != stock["id"]
    ]
    saved = current_stock(db)
    assert saved["quantity_on_hand"] == stock["quantity_on_hand"] + delta
    assert saved["updated_at"] > stock["updated_at"]
    assert result.quantity_delta == delta
    assert result.created_at.utcoffset() is not None
    with db["engine"].connect() as conn:
        op = conn.execute(select(InventoryOperation.__table__).where(
            InventoryOperation.id == result.operation_id,
        )).mappings().one()
        movement = conn.execute(select(InventoryMovement.__table__).where(
            InventoryMovement.id == result.movement_id,
        )).mappings().one()
    assert op["kind"] == "adjustment" and op["recorded_by_user_id"] == db["actor"]
    assert op["order_id"] is op["reverses_operation_id"] is None
    assert movement["is_opening"] is False
    assert movement["quantity_delta"] == delta
    assert movement["operation_id"] == result.operation_id
    with Session(db["engine"]) as session:
        assert reconcile_inventory(session, db["restaurant"], result.ingredient_id).status == "reconciled"


def test_retry_after_later_adjustment_returns_original_without_writes(initialized):
    db = initialized
    first = adjust(db)
    adjust(db, adjustment_input(db, idempotency_key=uuid4(), quantity_delta=Decimal("2")))
    before = snapshot(db)
    assert adjust(db) == first
    assert snapshot(db) == before


@pytest.mark.parametrize("field,value", [
    ("quantity_delta", Decimal("2")), ("reason", "Changed"), ("unit", "kg"), ("ingredient_id", 2147483647),
])
def test_conflicting_retry_rolls_back(initialized, field, value):
    db = initialized
    adjust(db)
    rejects(db, "idempotency_conflict", lambda: adjust(db, adjustment_input(db, **{field: value})))


def test_opening_key_cannot_be_reused_for_adjustment(initialized):
    db = initialized
    rejects(db, "idempotency_conflict", lambda: adjust(
        db, adjustment_input(db, idempotency_key=db["request"].idempotency_key),
    ))


@pytest.mark.parametrize("case", ["uninitialized", "missing"])
def test_unknown_or_uninitialized_balance_is_not_created(opening_db, case):
    db = opening_db
    db["adjustment_key"] = uuid4()
    if case == "missing":
        with db["engine"].begin() as conn:
            conn.execute(delete(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id))
    rejects(db, "unknown_stock" if case == "missing" else "stock_not_initialized", lambda: adjust(db))


def test_wrong_unit_rejected(initialized):
    rejects(initialized, "unit_mismatch", lambda: adjust(initialized, adjustment_input(initialized, unit="kg")))


@pytest.mark.parametrize("retry", [False, True])
@pytest.mark.parametrize("change", [{"is_active": False}, {"role": "staff"}])
def test_actor_eligibility_rechecked(initialized, retry, change):
    db = initialized
    if retry:
        adjust(db)
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(**change))
    rejects(db, "actor_not_eligible", lambda: adjust(db))


def test_owner_adjustment_is_eligible(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        conn.execute(update(User).where(User.id == db["actor"]).values(role="owner"))
    assert adjust(db).quantity_delta == Decimal("1.25")


@pytest.mark.parametrize("field", ["actor", "restaurant"])
def test_missing_or_wrong_actor_context_rejected(initialized, field):
    rejects(initialized, "actor_not_eligible", lambda: adjust(initialized, **{field: 2147483647}))


def test_same_restaurant_different_actor_conflicts_on_retry(initialized):
    db = initialized
    adjust(db)
    with db["engine"].begin() as conn:
        actor = conn.scalar(User.__table__.insert().values(
            restaurant_id=db["restaurant"], name="Other manager", email="other@example.test",
            role="manager", is_active=True,
        ).returning(User.id))
    rejects(db, "idempotency_conflict", lambda: adjust(db, actor=actor))


def test_missing_ingredient_rejected(initialized):
    db = initialized
    rejects(db, "ingredient_not_found", lambda: adjust(db, adjustment_input(db, ingredient_id=2147483647)))


def test_other_restaurant_ingredient_rejected(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        other = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        ingredient = conn.scalar(Ingredient.__table__.insert().values(
            restaurant_id=other, name="Other flour", unit="grams", unit_cost=1, is_active=True,
        ).returning(Ingredient.id))
    rejects(db, "ingredient_not_found", lambda: adjust(db, adjustment_input(db, ingredient_id=ingredient)))


def test_cross_restaurant_balance_is_not_hidden(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        other = conn.scalar(Restaurant.__table__.insert().values(
            name="Other", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        conn.execute(Inventory.__table__.insert().values(
            restaurant_id=other, ingredient_id=db["request"].ingredient_id, quantity_on_hand=1,
        ))
    rejects(db, "stock_ownership_inconsistent", lambda: adjust(db))


@pytest.mark.parametrize("retry", [False, True])
def test_discrepancy_is_rejected_without_repair(initialized, retry):
    db = initialized
    if retry:
        adjust(db)
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=0))
    rejects(db, "reconciliation_failed", lambda: adjust(db))


def test_invalid_history_unit_is_rejected(initialized):
    db = initialized
    with db["engine"].begin() as conn:
        conn.execute(update(InventoryMovement).values(unit="kilograms"))
    rejects(db, "reconciliation_failed", lambda: adjust(db))


@pytest.mark.parametrize("corruption", ["quantity_delta", "missing", "extra"])
def test_retry_validates_original_movement(initialized, corruption):
    db = initialized
    result = adjust(db)
    with db["engine"].begin() as conn:
        if corruption == "quantity_delta":
            conn.execute(update(InventoryMovement).where(InventoryMovement.id == result.movement_id)
                         .values(quantity_delta=2))
        elif corruption == "missing":
            conn.execute(delete(InventoryMovement).where(InventoryMovement.id == result.movement_id))
        else:
            other = conn.scalar(select(Inventory.ingredient_id).where(
                Inventory.ingredient_id != db["request"].ingredient_id,
            ))
            conn.execute(InventoryMovement.__table__.insert().values(
                restaurant_id=db["restaurant"], operation_id=result.operation_id,
                ingredient_id=other, quantity_delta=1, unit="grams", is_opening=False,
            ))
    rejects(db, "adjustment_history_inconsistent", lambda: adjust(db))


def test_balance_limit_rejects_whole_adjustment(initialized):
    db = initialized
    rejects(db, "balance_out_of_range", lambda: adjust(db, adjustment_input(db, quantity_delta=Decimal("99999999.9999"))))


def test_maximum_balance_is_exact_and_next_increment_rejected(initialized):
    db = initialized
    with localcontext(Context(prec=40)):
        quantity = Decimal("99999999.9999") - current_stock(db)["quantity_on_hand"]
    with localcontext() as context:
        context.prec = 6
        context.traps[Inexact] = True
        adjust(db, adjustment_input(db, quantity_delta=quantity))
    assert current_stock(db)["quantity_on_hand"] == Decimal("99999999.9999")
    rejects(db, "balance_out_of_range", lambda: adjust(
        db, adjustment_input(db, idempotency_key=uuid4(), quantity_delta=Decimal("0.0001")),
    ))


@pytest.mark.parametrize("point", ["after_movement", "after_balance", "before_commit"])
def test_injected_failure_rolls_back_all_business_records(initialized, point):
    db = initialized
    before = snapshot(db)
    def fail_after(conn, cursor, statement, params, context, many):
        expected = "INSERT INTO inventory_movements" if point == "after_movement" else "UPDATE inventory "
        if statement.lstrip().startswith(expected):
            raise RuntimeError("Injected adjustment failure")
    def fail_commit(unused):
        raise RuntimeError("Injected adjustment failure")
    with Session(db["engine"]) as session:
        target, name, callback = (
            (session, "before_commit", fail_commit) if point == "before_commit"
            else (db["engine"], "after_cursor_execute", fail_after)
        )
        event.listen(target, name, callback)
        try:
            with pytest.raises(RuntimeError, match="Injected adjustment failure"):
                record_inventory_adjustment(session, db["restaurant"], db["actor"], adjustment_input(db))
            assert not session.in_transaction()
        finally:
            event.remove(target, name, callback)
    assert snapshot(db) == before


def test_post_write_reconciliation_failure_rolls_back(initialized, monkeypatch):
    import app.services.inventory_adjustment as service
    db = initialized
    original = service.update_adjustment_balance
    def bad_update(session, balance_id, quantity):
        return original(session, balance_id, quantity + Decimal("1"))
    monkeypatch.setattr(service, "update_adjustment_balance", bad_update)
    rejects(db, "reconciliation_failed", lambda: adjust(db))


@pytest.mark.parametrize("pending", [False, True])
def test_caller_transaction_or_pending_work_not_committed(initialized, pending):
    db = initialized
    before = snapshot(db)
    with Session(db["engine"]) as session:
        if pending:
            session.add(Restaurant(name="Pending", currency="USD", timezone="UTC"))
        else:
            session.begin()
        with pytest.raises(InventoryAdjustmentError, match="fresh_session_required"):
            record_inventory_adjustment(session, db["restaurant"], db["actor"], adjustment_input(db))
        session.rollback()
    assert snapshot(db) == before


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ"])
def test_unsupported_isolation_rejected(initialized, isolation):
    db = initialized
    before = snapshot(db)
    with Session(db["engine"].execution_options(isolation_level=isolation)) as session:
        with pytest.raises(InventoryAdjustmentError, match="read_committed_transaction_required"):
            record_inventory_adjustment(session, db["restaurant"], db["actor"], adjustment_input(db))
    assert snapshot(db) == before


def test_external_connection_transaction_not_committed(initialized):
    db = initialized
    before = snapshot(db)
    with db["engine"].connect() as conn, conn.begin():
        with Session(conn) as session:
            with pytest.raises(InventoryAdjustmentError, match="engine_bound_session_required"):
                record_inventory_adjustment(session, db["restaurant"], db["actor"], adjustment_input(db))
        assert conn.in_transaction()
    assert snapshot(db) == before


def test_bypassed_model_is_rejected_before_queries(initialized):
    db = initialized
    calls = []
    def capture(*args): calls.append(True)
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        with pytest.raises(ValidationError):
            adjust(db, adjustment_input(db, quantity_delta=Decimal("0")))
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
    assert not calls


@pytest.mark.parametrize("race", ["same_key", "different_keys", "conflicting_payload", "overflow", "insufficient", "opposite_signs"])
def test_concurrent_adjustments_preserve_exact_stock_and_retry_semantics(initialized, race):
    db = initialized
    first = adjustment_input(db)
    other = first
    if race == "different_keys":
        other = adjustment_input(db, idempotency_key=uuid4())
    elif race == "conflicting_payload":
        other = adjustment_input(db, quantity_delta=Decimal("2"))
    elif race == "overflow":
        first = adjustment_input(db, quantity_delta=Decimal("60000000"))
        other = adjustment_input(db, quantity_delta=Decimal("60000000"), idempotency_key=uuid4())
    elif race == "insufficient":
        delta = (current_stock(db)["quantity_on_hand"] * Decimal("0.75")).copy_negate()
        first = adjustment_input(db, quantity_delta=delta)
        other = adjustment_input(db, quantity_delta=delta, idempotency_key=uuid4())
    elif race == "opposite_signs":
        other = adjustment_input(db, quantity_delta=Decimal("-1.25"), idempotency_key=uuid4())
    barrier = Barrier(2, timeout=5)
    before = current_stock(db)["quantity_on_hand"]
    def attempt(value):
        barrier.wait()
        try:
            return adjust(db, value)
        except InventoryAdjustmentError as error:
            return error.code
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt, value) for value in [first, other]]
        outcomes = [future.result(timeout=20) for future in futures]
    successes = [r for r in outcomes if not isinstance(r, str)]
    failures = [r for r in outcomes if isinstance(r, str)]
    if race == "same_key":
        assert len(successes) == 2 and successes[0] == successes[1] and not failures
    elif race in {"different_keys", "opposite_signs"}:
        assert len(successes) == 2 and not failures
    else:
        assert len(successes) == 1
        assert failures == [{"overflow": "balance_out_of_range", "insufficient": "insufficient_stock"}.get(race, "idempotency_conflict")]
    unique = {r.operation_id: r.quantity_delta for r in successes}
    assert current_stock(db)["quantity_on_hand"] == before + sum(unique.values())
    data = snapshot(db)
    assert len(data["inventory_operations"]) == len(data["inventory_movements"]) == 1 + len(unique)
    with Session(db["engine"]) as session:
        assert reconcile_inventory(session, db["restaurant"], first.ingredient_id).status == "reconciled"


@pytest.mark.parametrize("delta", [Decimal("0.0001"), Decimal("-0.0001")])
def test_minimum_delta_is_applied_exactly(initialized, delta):
    db = initialized
    before = current_stock(db)["quantity_on_hand"]
    assert adjust(db, adjustment_input(db, quantity_delta=delta)).quantity_delta == delta
    assert current_stock(db)["quantity_on_hand"] == before + delta


def test_negative_delta_cannot_exceed_stock(initialized):
    db = initialized
    rejects(db, "insufficient_stock", lambda: adjust(
        db, adjustment_input(db, quantity_delta=Decimal("-99999999.9999")),
    ))


def test_exact_depletion_and_refill_at_bounds_preserves_retry_evidence(opening_db):
    db = opening_db
    maximum = Decimal("99999999.9999")
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=maximum, updated_at=db["request"].expected_updated_at))
    opening = db["request"].model_copy(update={"expected_quantity_on_hand": maximum})
    with Session(db["engine"]) as session:
        record_inventory_opening(session, db["restaurant"], db["actor"], opening)
    db["adjustment_key"] = uuid4()
    remove = adjustment_input(db, quantity_delta=maximum.copy_negate())
    with localcontext() as context:
        context.prec = 6
        context.traps[Inexact] = True
        original = adjust(db, remove)
        assert adjust(db, remove) == original
        assert current_stock(db)["quantity_on_hand"] == Decimal("0.0000")
        adjust(db, adjustment_input(db, idempotency_key=uuid4(), quantity_delta=maximum))
        assert adjust(db, remove) == original
    assert current_stock(db)["quantity_on_hand"] == maximum
    with db["engine"].connect() as conn:
        assert conn.scalar(select(InventoryMovement.quantity_delta).where(
            InventoryMovement.id == original.movement_id,
        )) == maximum.copy_negate()


def test_sign_change_on_same_key_conflicts(initialized):
    db = initialized
    adjust(db)
    rejects(db, "idempotency_conflict", lambda: adjust(
        db, adjustment_input(db, quantity_delta=Decimal("-1.25")),
    ))


@pytest.mark.parametrize("kind", ["receipt", "waste"])
@pytest.mark.parametrize("adjustment_first", [False, True])
def test_cross_kind_keys_cannot_be_reused(initialized, kind, adjustment_first):
    from app.schemas.inventory_receipt import InventoryReceiptRequest
    from app.schemas.inventory_waste import InventoryWasteRequest
    from app.services.inventory_receipt import InventoryReceiptError, record_inventory_receipt
    from app.services.inventory_waste import InventoryWasteError, record_inventory_waste
    db = initialized
    value = adjustment_input(db)
    schema, service, error = (
        (InventoryReceiptRequest, record_inventory_receipt, InventoryReceiptError)
        if kind == "receipt" else (InventoryWasteRequest, record_inventory_waste, InventoryWasteError)
    )
    other = schema(
        ingredient_id=value.ingredient_id, idempotency_key=value.idempotency_key,
        quantity="1.25", unit=value.unit, reason=value.reason,
    )
    def call_other():
        with Session(db["engine"]) as session:
            return service(session, db["restaurant"], db["actor"], other)
    if adjustment_first:
        adjust(db)
        before = snapshot(db)
        with pytest.raises(error, match="idempotency_conflict"):
            call_other()
        assert snapshot(db) == before
    else:
        call_other()
        rejects(db, "idempotency_conflict", lambda: adjust(db))


@pytest.mark.parametrize("kind", ["receipt", "waste"])
def test_concurrent_other_stock_operation_and_adjustment_have_no_lost_update(initialized, kind):
    from app.schemas.inventory_receipt import InventoryReceiptRequest
    from app.schemas.inventory_waste import InventoryWasteRequest
    from app.services.inventory_receipt import record_inventory_receipt
    from app.services.inventory_waste import record_inventory_waste
    db = initialized
    before = current_stock(db)["quantity_on_hand"]
    barrier = Barrier(2, timeout=5)
    schema, service = (
        (InventoryReceiptRequest, record_inventory_receipt) if kind == "receipt"
        else (InventoryWasteRequest, record_inventory_waste)
    )
    def other():
        barrier.wait()
        with Session(db["engine"]) as session:
            return service(session, db["restaurant"], db["actor"], schema(
                ingredient_id=db["request"].ingredient_id, idempotency_key=uuid4(),
                quantity="2", unit=db["request"].expected_unit, reason="Synthetic other operation",
            ))
    def adjustment():
        barrier.wait()
        return adjust(db, adjustment_input(db, quantity_delta=Decimal("-1.25")))
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(other), executor.submit(adjustment)]
        results = [future.result(timeout=20) for future in futures]
    expected = before + (Decimal("2") if kind == "receipt" else Decimal("-2")) - Decimal("1.25")
    assert current_stock(db)["quantity_on_hand"] == expected
    assert results[0].operation_id != results[1].operation_id
    state = snapshot(db)
    assert len(state["inventory_operations"]) == len(state["inventory_movements"]) == 3
    with Session(db["engine"]) as session:
        assert reconcile_inventory(
            session, db["restaurant"], db["request"].ingredient_id,
        ).status == "reconciled"


def test_initialized_zero_rejects_negative_but_accepts_positive_adjustment(opening_db):
    db = opening_db
    with db["engine"].begin() as conn:
        conn.execute(update(Inventory).where(Inventory.ingredient_id == db["request"].ingredient_id)
                     .values(quantity_on_hand=0, updated_at=db["request"].expected_updated_at))
    with Session(db["engine"]) as session:
        record_inventory_opening(
            session, db["restaurant"], db["actor"],
            db["request"].model_copy(update={"expected_quantity_on_hand": Decimal("0")}),
        )
    db["adjustment_key"] = uuid4()
    rejects(db, "insufficient_stock", lambda: adjust(
        db, adjustment_input(db, quantity_delta=Decimal("-0.0001")),
    ))
    assert adjust(db).quantity_delta == Decimal("1.25")
    assert current_stock(db)["quantity_on_hand"] == Decimal("1.25")
