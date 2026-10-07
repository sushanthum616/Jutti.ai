"""Opt-in cancellation lifecycle checks on an empty guarded PostgreSQL scratch DB."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from ipaddress import ip_address
import os
from pathlib import Path
from threading import Event
from time import monotonic
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import create_engine, delete, event, func, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, DBAPIError
from sqlalchemy.orm import Session

from app.models import (
    Base, Ingredient, Inventory, InventoryMovement, InventoryOperation, MenuItem,
    Order, OrderCancellation, OrderItem, RecipeItem, Restaurant, User,
)
from app.schemas import OrderCancellationRequest, OrderCompletionRequest
from app.schemas.inventory_opening import InventoryOpeningRequest
from app.seed import seed_demo
import app.services.order_cancellation as cancellation_service
import app.services.order_completion as completion_service
from app.services.inventory_opening import record_inventory_opening
from app.services.inventory_reconciliation import reconcile_inventory
from app.services.order_cancellation import OrderCancellationError, record_order_cancellation
from app.services.order_completion import OrderCompletionError, record_order_completion


def scratch_database_url(raw):
    """Reject routing overrides before constructing any database engine."""
    try:
        url = make_url(raw)
    except (ArgumentError, TypeError):
        raise ValueError("Invalid scratch database URL") from None
    if (url.drivername != "postgresql+psycopg"
            or url.host not in {"localhost", "127.0.0.1", "::1"}
            or not (url.database or "").startswith("restropilot_seed_test_")
            or url.query):
        raise ValueError("Unsafe scratch database destination")
    return url


def require_loopback_address(address):
    """Use the effective client peer, including Docker localhost forwarding."""
    try:
        if not isinstance(address, str) or not ip_address(address).is_loopback:
            raise ValueError("Non-loopback database peer")
    except (ValueError, TypeError):
        raise ValueError("Non-loopback database peer") from None


def verify_scratch_connection(connection, unused_record):
    require_loopback_address(getattr(connection.info, "hostaddr", None))


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "[::1]"])
def test_scratch_guard_accepts_plain_local_urls(host):
    assert scratch_database_url(
        f"postgresql+psycopg://{host}:5432/restropilot_seed_test_guard",
    ).database == "restropilot_seed_test_guard"


@pytest.mark.parametrize("raw", [
    "postgresql+psycopg://remote.example/restropilot_seed_test_guard",
    "postgresql+psycopg://localhost/restropilot",
    "postgresql://localhost/restropilot_seed_test_guard",
    "postgresql+psycopg://localhost/restropilot_seed_test_guard?host=remote.example",
    "postgresql+psycopg://localhost/restropilot_seed_test_guard?hostaddr=203.0.113.1",
    "postgresql+psycopg://localhost/restropilot_seed_test_guard?service=remote",
    "postgresql+psycopg://localhost/restropilot_seed_test_guard?options=-c%20search_path=other",
    "invalid-url",
])
def test_scratch_guard_rejects_nonlocal_targets_and_query_overrides(raw):
    with pytest.raises(ValueError):
        scratch_database_url(raw)


@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
def test_scratch_guard_accepts_effective_loopback_peer(address):
    require_loopback_address(address)


@pytest.mark.parametrize("address", [None, "", "localhost", "invalid", "203.0.113.1", "172.18.0.2", b"127.0.0.1", 2130706433])
def test_scratch_guard_rejects_unverified_peer(address):
    with pytest.raises(ValueError):
        require_loopback_address(address)


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    try:
        url = scratch_database_url(raw)
    except ValueError:
        pytest.fail("Refusing non-local/non-scratch database or URL overrides.", pytrace=False)
    head = ScriptDirectory.from_config(Config(
        str(Path(__file__).resolve().parents[1] / "alembic.ini"),
    )).get_current_head()
    assert head == "9eaf31c8d742"
    assert len(Base.metadata.tables) == 17
    engine = create_engine(url, hide_parameters=True, connect_args={
        "options": "-c lock_timeout=8000 -c statement_timeout=15000",
    })
    event.listen(engine, "connect", verify_scratch_connection)
    safe = False
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == url.database
            assert c.scalar(text("SELECT version_num FROM alembic_version")) == head
            assert set(inspect(c).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all(c.scalar(select(func.count()).select_from(t)) == 0
                       for t in Base.metadata.sorted_tables)
        safe = True
        with Session(engine) as s, s.begin():
            seed_demo(s)
        with engine.begin() as c:
            restaurant = c.scalar(select(Restaurant.id))
            actor = c.scalar(select(User.id))
            order = c.scalar(select(Order.id).where(Order.status == "open"))
            menus = dict(c.execute(select(MenuItem.name, MenuItem.id)).tuples().all())
            ingredients = dict(c.execute(select(Ingredient.name, Ingredient.id)).tuples().all())
            c.execute(update(Order).where(Order.id == order).values(recorded_by_user_id=actor))
            c.execute(update(OrderItem).where(OrderItem.order_id == order).values(quantity=2))
            c.execute(insert(OrderItem).values(
                restaurant_id=restaurant, order_id=order, menu_item_id=menus["Rice Side"],
                quantity=1, sale_price=Decimal("4.00"),
            ))
            foreign = c.scalar(insert(Restaurant).values(
                name="Foreign cancellation scope", currency="USD", timezone="UTC",
            ).returning(Restaurant.id))
            foreign_actor = c.scalar(insert(User).values(
                restaurant_id=foreign, name="Foreign owner", email="foreign-cancel@example.test",
                role="owner", is_active=True,
            ).returning(User.id))
            foreign_order = c.scalar(insert(Order).values(restaurant_id=foreign).returning(Order.id))
            manager = c.scalar(insert(User).values(
                restaurant_id=restaurant, name="Other eligible manager", email="manager-cancel@example.test",
                role="manager", is_active=True,
            ).returning(User.id))
        yield dict(engine=engine, restaurant=restaurant, actor=actor, order=order,
                   menus=menus, ingredients=ingredients, key=uuid4(), foreign=foreign,
                   foreign_actor=foreign_actor, foreign_order=foreign_order, manager=manager)
    finally:
        if safe:
            with engine.begin() as c:
                assert c.scalar(text("SELECT current_database()")) == url.database
                assert c.scalar(text("SELECT version_num FROM alembic_version")) == head
                for table in reversed(Base.metadata.sorted_tables):
                    c.execute(delete(table))
        engine.dispose()


def request(db, **changes):
    return OrderCancellationRequest(order_id=db["order"], idempotency_key=db["key"],
                                    reason=" Reviewed cancellation ").model_copy(update=changes)


def invoke(db, value=None, *, actor=None, restaurant=None, session=None):
    args = (db["restaurant"] if restaurant is None else restaurant,
            db["actor"] if actor is None else actor, value or request(db))
    if session is not None:
        return record_order_cancellation(session, *args)
    with Session(db["engine"]) as s:
        return record_order_cancellation(s, *args)


def snapshot(db):
    with db["engine"].connect() as c:
        return {t.name: list(c.execute(select(t).order_by(t.c.id)).tuples())
                for t in Base.metadata.sorted_tables}


def reject(db, code, action):
    before = snapshot(db)
    with pytest.raises(OrderCancellationError) as error:
        action()
    assert error.value.code == code
    assert str(error.value) == code
    assert error.value.__cause__ is None
    assert snapshot(db) == before


def new_order(db):
    with db["engine"].begin() as c:
        return c.scalar(insert(Order).values(restaurant_id=db["restaurant"]).returning(Order.id))


def initialize(db):
    with db["engine"].connect() as c:
        rows = c.execute(select(Inventory.__table__).order_by(Inventory.ingredient_id)).mappings().all()
    for row in rows:
        with Session(db["engine"]) as s:
            record_inventory_opening(s, db["restaurant"], db["actor"], InventoryOpeningRequest(
                ingredient_id=row["ingredient_id"], idempotency_key=uuid4(),
                expected_quantity_on_hand=row["quantity_on_hand"], expected_unit="grams",
                expected_updated_at=row["updated_at"], reason="Reviewed synthetic opening",
            ))


def assert_reconciled(db):
    for ingredient in db["ingredients"].values():
        with Session(db["engine"]) as s:
            assert reconcile_inventory(s, db["restaurant"], ingredient).status == "reconciled"


def completion(db, *, session=None):
    value = OrderCompletionRequest(order_id=db["order"], idempotency_key=uuid4(), reason="Reviewed completion")
    if session is not None:
        return record_order_completion(session, db["restaurant"], db["actor"], value)
    with Session(db["engine"]) as s:
        return record_order_completion(s, db["restaurant"], db["actor"], value)


def test_success_one_commit_and_only_status_and_evidence_change(db):
    before = snapshot(db)
    commits = []
    with Session(db["engine"]) as s:
        event.listen(s, "after_commit", lambda unused: commits.append(True))
        result = invoke(db, session=s)
        assert not s.in_transaction()
    assert commits == [True]
    after = snapshot(db)
    for name in before.keys() - {"orders", "order_cancellations"}:
        assert after[name] == before[name]
    previous = next(r for r in before["orders"] if r.id == db["order"])
    saved = next(r for r in after["orders"] if r.id == db["order"])
    assert saved._mapping == {**dict(previous._mapping), "status": "cancelled"}
    assert saved.created_at == previous.created_at
    assert saved.recorded_by_user_id == db["actor"]
    assert saved.completed_at is None
    assert [r for r in after["orders"] if r.id != db["order"]] == [r for r in before["orders"] if r.id != db["order"]]
    assert len(after["order_cancellations"]) == 1
    evidence = after["order_cancellations"][0]
    assert result.cancellation_id == evidence.id
    assert result.cancelled_at == evidence.cancelled_at
    assert result.cancelled_at.utcoffset() is not None
    assert result.cancelled_by_user_id == db["actor"]
    assert result.cancellation_reason == " Reviewed cancellation "
    assert result.restaurant_id == db["restaurant"] and result.order_id == db["order"]
    assert result.status == "cancelled"


@pytest.mark.parametrize("case", ["empty", "inactive", "no_recipes", "uninitialized", "missing_stock", "discrepant"])
def test_cancellation_needs_no_recipe_or_stock_read_or_stock_lock(db, case):
    if case == "discrepant":
        initialize(db)
    with db["engine"].begin() as c:
        if case == "empty": c.execute(delete(OrderItem).where(OrderItem.order_id == db["order"]))
        elif case == "inactive":
            c.execute(update(MenuItem).values(is_active=False))
            c.execute(update(Ingredient).values(is_active=False))
        elif case == "no_recipes": c.execute(delete(RecipeItem))
        elif case == "missing_stock": c.execute(delete(Inventory))
        elif case == "discrepant": c.execute(update(Inventory).values(quantity_on_hand=Decimal("1")))
    before = snapshot(db)
    statements = []
    def capture(conn, cursor, statement, params, context, many): statements.append(statement.lower())
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        invoke(db)
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
    after = snapshot(db)
    for table in {"inventory", "inventory_operations", "inventory_movements", "ingredients", "recipe_items"}:
        assert after[table] == before[table]
    for statement in statements:
        assert " from inventory " not in statement and " from inventory\n" not in statement
        assert " from inventory_movements" not in statement
        assert " from recipe_items" not in statement
        assert " from ingredients" not in statement
        if "inventory_operations" in statement:
            assert "for update" not in statement and "for share" not in statement
            assert not statement.lstrip().startswith(("insert", "update", "delete"))


def test_matching_and_lost_response_replay_return_original_without_writes(db):
    original = invoke(db)
    before = snapshot(db)
    statements = []
    def capture(conn, cursor, statement, params, context, many): statements.append(statement.lower().lstrip())
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        for _ in range(3): assert invoke(db) == original
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
    assert snapshot(db) == before
    assert not any(s.startswith(("insert", "update", "delete")) for s in statements)


@pytest.mark.parametrize("change", ["reason", "space", "actor", "order"])
def test_same_key_changed_canonical_input_conflicts(db, change):
    invoke(db)
    kwargs = {}
    value = request(db)
    if change == "reason": value = request(db, reason="Changed cancellation")
    elif change == "space": value = request(db, reason="Reviewed cancellation")
    elif change == "actor": kwargs["actor"] = db["manager"]
    else: value = request(db, order_id=new_order(db))
    reject(db, "idempotency_conflict", lambda: invoke(db, value, **kwargs))


def test_different_key_and_legacy_cancelled_do_not_backfill(db):
    invoke(db)
    reject(db, "already_cancelled", lambda: invoke(db, request(db, idempotency_key=uuid4())))
    legacy = new_order(db)
    with db["engine"].begin() as c:
        c.execute(update(Order).where(Order.id == legacy).values(status="cancelled"))
    reject(db, "already_cancelled", lambda: invoke(db, request(db, order_id=legacy, idempotency_key=uuid4())))


@pytest.mark.parametrize("replay", [False, True])
@pytest.mark.parametrize("case", ["staff", "inactive", "missing", "foreign"])
def test_actor_eligibility_precedes_new_and_replay(db, replay, case):
    if replay: invoke(db)
    actor = db["actor"]
    with db["engine"].begin() as c:
        if case == "staff": c.execute(update(User).where(User.id == actor).values(role="staff"))
        elif case == "inactive": c.execute(update(User).where(User.id == actor).values(is_active=False))
        elif case == "missing": actor = 2147483647
        else: actor = db["foreign_actor"]
    reject(db, "actor_not_eligible", lambda: invoke(db, actor=actor))


@pytest.mark.parametrize("case", ["missing", "foreign"])
def test_scoped_order_existence_precedes_key_disclosure(db, case):
    invoke(db)
    target = 2147483647 if case == "missing" else db["foreign_order"]
    reject(db, "order_not_found", lambda: invoke(db, request(db, order_id=target)))


def test_valid_completed_rejects_and_known_key_conflict_precedes_terminal(db):
    with db["engine"].connect() as c:
        completed = c.scalar(select(Order.id).where(Order.status == "completed"))
    reject(db, "already_completed", lambda: invoke(db, request(db, order_id=completed)))
    invoke(db)
    reject(db, "idempotency_conflict", lambda: invoke(db, request(db, order_id=completed)))


@pytest.mark.parametrize("case", ["open_completed_at", "open_evidence", "completed_evidence", "line_scope", "menu_scope"])
def test_detectable_state_and_scope_corruption_is_not_repaired(db, case):
    if "evidence" in case: invoke(db)
    with db["engine"].begin() as c:
        if case == "open_completed_at":
            c.execute(update(Order).where(Order.id == db["order"]).values(completed_at=func.now()))
        elif case == "open_evidence":
            c.execute(update(Order).where(Order.id == db["order"]).values(status="open"))
        elif case == "completed_evidence":
            c.execute(update(Order).where(Order.id == db["order"]).values(status="completed", completed_at=func.now()))
        elif case == "line_scope":
            c.execute(update(OrderItem).where(OrderItem.order_id == db["order"]).values(restaurant_id=db["foreign"]))
        else:
            c.execute(update(MenuItem).where(MenuItem.id == db["menus"]["Rice Side"]).values(restaurant_id=db["foreign"]))
    reject(db, "order_state_inconsistent", lambda: invoke(db))


@pytest.mark.parametrize("kind", ["order_consumption", "reversal"])
def test_committed_order_linked_stock_history_rejected(db, kind):
    with db["engine"].begin() as c:
        original = None
        if kind == "reversal":
            original = c.scalar(insert(InventoryOperation).values(
                restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"], kind="receipt",
                idempotency_key=uuid4(), request_fingerprint="a" * 64, reason="Synthetic receipt",
            ).returning(InventoryOperation.id))
        c.execute(insert(InventoryOperation).values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"], kind=kind,
            order_id=db["order"], reverses_operation_id=original, idempotency_key=uuid4(),
            request_fingerprint="b" * 64, reason="Synthetic inconsistent order history",
        ))
    reject(db, "order_state_inconsistent", lambda: invoke(db))


@pytest.mark.parametrize("case", ["fingerprint", "reason"])
def test_evidence_own_fingerprint_corruption_precedes_incoming_conflict(db, case):
    invoke(db)
    with db["engine"].begin() as c:
        values = {"request_fingerprint": "0" * 64} if case == "fingerprint" else {"cancellation_reason": "Tampered reason"}
        c.execute(update(OrderCancellation).values(**values))
    reject(db, "order_state_inconsistent", lambda: invoke(db, request(db, reason="Changed request")))


@pytest.mark.parametrize("case", ["missing_menu", "malformed_line"])
def test_unrepresentable_child_records_reject_with_safe_error(db, monkeypatch, case):
    if case == "missing_menu":
        monkeypatch.setattr(cancellation_service, "lock_cancellation_menu", lambda *args: None)
    else:
        original = cancellation_service.get_cancellation_items
        def malformed(*args):
            rows = [dict(row) for row in original(*args)]
            rows[0]["quantity"] = True
            return rows
        monkeypatch.setattr(cancellation_service, "get_cancellation_items", malformed)
    reject(db, "order_state_inconsistent", lambda: invoke(db))


@pytest.mark.parametrize("point", ["evidence", "status", "commit"])
def test_injected_failure_rolls_back_owned_work_then_retry_succeeds(db, point):
    before = snapshot(db)
    def fail_after(conn, cursor, statement, params, context, many):
        prefix = {"evidence": "INSERT INTO order_cancellations", "status": "UPDATE orders"}[point]
        if statement.lstrip().startswith(prefix): raise RuntimeError("Injected cancellation failure")
    def fail_commit(s): raise RuntimeError("Injected cancellation failure")
    with Session(db["engine"]) as s:
        target, name, callback = (s, "before_commit", fail_commit) if point == "commit" else (db["engine"], "after_cursor_execute", fail_after)
        event.listen(target, name, callback)
        try:
            with pytest.raises(RuntimeError, match="Injected cancellation failure"): invoke(db, session=s)
            assert not s.in_transaction()
        finally:
            event.remove(target, name, callback)
    assert snapshot(db) == before
    assert invoke(db).order_id == db["order"]


@pytest.mark.parametrize("pending", [False, True])
def test_caller_transaction_or_pending_work_never_committed(db, pending):
    before = snapshot(db)
    with Session(db["engine"]) as s:
        if pending: s.add(Restaurant(name="Unrelated pending", currency="USD", timezone="UTC"))
        else: s.begin()
        with pytest.raises(OrderCancellationError, match="fresh_session_required"): invoke(db, session=s)
        s.rollback()
    assert snapshot(db) == before


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ", "SERIALIZABLE"])
def test_unsupported_transaction_isolation_rejected(db, isolation):
    before = snapshot(db)
    with Session(db["engine"].execution_options(isolation_level=isolation)) as s:
        with pytest.raises(OrderCancellationError, match="read_committed_transaction_required"): invoke(db, session=s)
    assert snapshot(db) == before


def test_connection_bound_session_rejected_without_touching_outer_transaction(db):
    before = snapshot(db)
    with db["engine"].connect() as c, c.begin():
        with Session(c) as s:
            with pytest.raises(OrderCancellationError, match="engine_bound_session_required"): invoke(db, session=s)
        assert c.in_transaction()
    assert snapshot(db) == before


def test_non_postgresql_engine_rejected_before_queries(db):
    engine = create_engine("sqlite://")
    try:
        with Session(engine) as s:
            with pytest.raises(OrderCancellationError, match="postgresql_required"): invoke(db, session=s)
    finally: engine.dispose()


def test_bypassed_request_revalidated_before_queries(db):
    calls = []
    def capture(*args): calls.append(True)
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        with pytest.raises(ValidationError): invoke(db, request(db, order_id=True))
    finally: event.remove(db["engine"], "before_cursor_execute", capture)
    assert not calls


@pytest.mark.parametrize("sqlstate,code", [("40P01", "transaction_retry_required"), ("40001", "transaction_retry_required"), ("55P03", "transaction_retry_required"), ("23503", "database_error")])
def test_database_errors_are_safe_and_owned_transaction_rolls_back(db, monkeypatch, sqlstate, code):
    class PrivateDatabaseError(Exception): pass
    original = cancellation_service.mark_order_cancelled
    def fail(*args, **kwargs):
        original(*args, **kwargs)
        error = PrivateDatabaseError("postgresql://private:password@private/secret")
        error.sqlstate = sqlstate
        raise DBAPIError("private SQL", {"secret": "private"}, error)
    monkeypatch.setattr(cancellation_service, "mark_order_cancelled", fail)
    reject(db, code, lambda: invoke(db))


def tagged_session(db, tag, pids):
    s = Session(db["engine"])
    def tag_connection(session, transaction, connection):
        connection.execute(text("SELECT set_config('application_name', :tag, true)"), {"tag": tag})
        pids[tag] = connection.scalar(text("SELECT pg_backend_pid()"))
    event.listen(s, "after_begin", tag_connection)
    return s


def wait_for_block(db, loser, winner, pids):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        with db["engine"].connect() as c:
            row = c.execute(text(
                "SELECT pid, pg_blocking_pids(pid) AS blockers FROM pg_stat_activity "
                "WHERE application_name = :tag"
            ), {"tag": loser}).mappings().one_or_none()
        if row is not None and winner in pids and pids[winner] in row["blockers"]:
            assert row["pid"] == pids[loser]
            return
    pytest.fail("Contender did not demonstrably wait on the winner PostgreSQL transaction")


@pytest.mark.parametrize("race", ["matching", "different_key", "changed_reason", "different_order_same_key", "different_order_same_key_rollback"])
def test_forced_cancellation_races_use_database_blocking_evidence(db, monkeypatch, race):
    value = request(db)
    if race == "different_key": value = request(db, idempotency_key=uuid4())
    elif race == "changed_reason": value = request(db, reason="Changed race reason")
    elif "different_order" in race: value = request(db, order_id=new_order(db))
    rollback = race.endswith("rollback")
    entered, release = Event(), Event()
    pids = {}
    tags = {"winner": "cancel-winner-" + str(uuid4()), "loser": "cancel-loser-" + str(uuid4())}
    original = cancellation_service.claim_cancellation
    def held_claim(s, *args, **kwargs):
        result = original(s, *args, **kwargs)
        if s.info.get("winner"):
            entered.set()
            assert release.wait(10)
            if rollback: raise RuntimeError("Winner rollback")
        return result
    monkeypatch.setattr(cancellation_service, "claim_cancellation", held_claim)
    def run(tag, req, winner=False):
        with tagged_session(db, tag, pids) as s:
            s.info["winner"] = winner
            try: return invoke(db, req, session=s)
            except OrderCancellationError as error: return error.code
            except RuntimeError as error:
                assert rollback and str(error) == "Winner rollback"
                return "rolled_back"
    before = snapshot(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(run, tags["winner"], request(db), True)
        try:
            assert entered.wait(5)
            second = pool.submit(run, tags["loser"], value)
            wait_for_block(db, tags["loser"], tags["winner"], pids)
        finally: release.set()
        outcomes = [first.result(timeout=20), second.result(timeout=20)]
    if race == "matching": assert outcomes[0] == outcomes[1]
    elif rollback:
        assert outcomes[0] == "rolled_back" and outcomes[1].order_id == value.order_id
    else:
        assert outcomes[1] == ("already_cancelled" if race == "different_key" else "idempotency_conflict")
    after = snapshot(db)
    assert len(after["order_cancellations"]) == 1
    for table in before.keys() - {"orders", "order_cancellations"}: assert before[table] == after[table]
    if "different_order" in race:
        open_id = db["order"] if rollback else value.order_id
        assert next(r.status for r in after["orders"] if r.id == open_id) == "open"


@pytest.mark.parametrize("winner,rollback", [("completion", False), ("cancellation", False), ("completion", True), ("cancellation", True)])
def test_forced_completion_cancellation_races_and_failed_winners(db, monkeypatch, winner, rollback):
    initialize(db)
    before = snapshot(db)
    entered, release, completion_claimed = Event(), Event(), Event()
    pids, claims = {}, []
    tags = {kind: kind + "-race-" + str(uuid4()) for kind in ["completion", "cancellation"]}
    service = completion_service if winner == "completion" else cancellation_service
    name = "get_completion_order" if winner == "completion" else "get_cancellation_order"
    original = getattr(service, name)
    def held_order(s, *args, **kwargs):
        row = original(s, *args, **kwargs)
        if kwargs.get("lock") and s.info.get("winner"):
            entered.set()
            assert release.wait(10)
            if rollback: raise RuntimeError("Winner rollback")
        return row
    monkeypatch.setattr(service, name, held_order)
    original_claim = completion_service.claim_completion_operation
    def capture_claim(s, **kwargs):
        operation = original_claim(s, **kwargs)
        if operation is not None:
            claims.append(operation["id"])
            completion_claimed.set()
        return operation
    monkeypatch.setattr(completion_service, "claim_completion_operation", capture_claim)
    def run(kind, is_winner):
        with tagged_session(db, tags[kind], pids) as s:
            s.info["winner"] = is_winner
            try: return completion(db, session=s) if kind == "completion" else invoke(db, session=s)
            except (OrderCompletionError, OrderCancellationError) as error: return error.code
            except RuntimeError as error:
                assert rollback and str(error) == "Winner rollback"
                return "rolled_back"
    loser = "cancellation" if winner == "completion" else "completion"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(run, winner, True)
        try:
            assert entered.wait(5)
            second = pool.submit(run, loser, False)
            if loser == "completion": assert completion_claimed.wait(5)
            wait_for_block(db, tags[loser], tags[winner], pids)
        finally: release.set()
        outcomes = [first.result(timeout=20), second.result(timeout=20)]
    transition = loser if rollback else winner
    if rollback: assert outcomes[0] == "rolled_back" and not isinstance(outcomes[1], str)
    else: assert outcomes[1] == ("already_completed" if winner == "completion" else "order_not_open")
    after = snapshot(db)
    saved_order = next(r for r in after["orders"] if r.id == db["order"])
    assert saved_order.status == ("completed" if transition == "completion" else "cancelled")
    if transition == "completion":
        assert len(after["order_cancellations"]) == 0
        result = outcomes[1] if rollback else outcomes[0]
        operations = [r for r in after["inventory_operations"] if r.order_id == db["order"]]
        assert [r.id for r in operations] == [result.operation_id]
        with db["engine"].connect() as c:
            balances = dict(c.execute(select(Ingredient.name, Inventory.quantity_on_hand)
                .join(Inventory, Inventory.ingredient_id == Ingredient.id)).tuples().all())
        assert balances == {"Rice": Decimal("4600"), "Chickpeas": Decimal("2800"), "Tomato": Decimal("1900")}
    else:
        assert len(after["order_cancellations"]) == 1
        assert claims  # Completion really claimed its key, including before its order wait.
        for table in {"inventory", "inventory_operations", "inventory_movements"}: assert before[table] == after[table]
        assert not {r.id for r in after["inventory_operations"]}.intersection(claims)
    for table in before.keys() - {"orders", "order_cancellations", "inventory", "inventory_operations", "inventory_movements"}:
        assert before[table] == after[table]
    original_order = next(r for r in before["orders"] if r.id == db["order"])
    assert saved_order.created_at == original_order.created_at
    assert saved_order.recorded_by_user_id == original_order.recorded_by_user_id
    assert [r for r in before["orders"] if r.id != db["order"]] == [r for r in after["orders"] if r.id != db["order"]]
    assert_reconciled(db)


def test_open_evidence_inconsistency_precedes_known_key_conflict(db):
    invoke(db)
    with db["engine"].begin() as c:
        c.execute(update(Order).where(Order.id == db["order"]).values(status="open"))
    reject(db, "order_state_inconsistent", lambda: invoke(db, request(db, reason="Conflicting incoming reason")))


@pytest.mark.parametrize("field,value", [
    ("request_fingerprint", "A" * 64), ("request_fingerprint", "bad"),
    ("cancelled_at", None), ("cancelled_at", datetime(2026, 1, 1)),
    ("cancelled_at", 1767225600), ("idempotency_key", None),
    ("cancelled_by_user_id", True), ("cancellation_reason", "   "),
])
def test_constraint_protected_malformed_saved_evidence_fails_closed(db, monkeypatch, field, value):
    invoke(db)
    original = cancellation_service.get_order_cancellations
    def malformed(*args):
        rows = [dict(row) for row in original(*args)]
        rows[0][field] = value
        return rows
    # PostgreSQL constraints prevent storing these values; simulate a broken
    # loader instead of disabling constraints or corrupting scratch schema.
    monkeypatch.setattr(cancellation_service, "get_order_cancellations", malformed)
    reject(db, "order_state_inconsistent", lambda: invoke(db, request(db, reason="Different request")))


@pytest.mark.parametrize("kind", ["opening", "receipt", "adjustment", "waste"])
def test_stock_history_rejection_is_not_limited_to_consumption_kind(db, monkeypatch, kind):
    with db["engine"].begin() as c:
        c.execute(insert(InventoryOperation).values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"], kind=kind,
            idempotency_key=uuid4(), request_fingerprint="a" * 64, reason="Synthetic stock history",
        ))
    # The schema excludes an order_id on these operation kinds. The repository
    # must nevertheless reject any detected link, without a consumption filter.
    monkeypatch.setattr(cancellation_service, "order_has_stock_history", lambda *args: True)
    reject(db, "order_state_inconsistent", lambda: invoke(db))


def test_cancellation_key_namespace_is_independent_of_inventory_operations(db):
    with db["engine"].begin() as c:
        c.execute(insert(InventoryOperation).values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"], kind="receipt",
            idempotency_key=db["key"], request_fingerprint="a" * 64, reason="Independent synthetic key",
        ))
    before = snapshot(db)
    assert invoke(db).order_id == db["order"]
    after = snapshot(db)
    for table in {"inventory", "inventory_operations", "inventory_movements"}:
        assert before[table] == after[table]


def test_real_lock_timeout_returns_safe_retry_and_leaves_no_claim(db):
    before = snapshot(db)
    with db["engine"].connect() as blocker, blocker.begin():
        blocker.execute(select(Order.id).where(Order.id == db["order"]).with_for_update(key_share=True))
        with Session(db["engine"]) as s:
            def short_timeout(session, transaction, connection):
                connection.execute(text("SET LOCAL lock_timeout = '100ms'"))
            event.listen(s, "after_begin", short_timeout)
            with pytest.raises(OrderCancellationError, match="transaction_retry_required"):
                invoke(db, session=s)
            assert not s.in_transaction()
    assert snapshot(db) == before
    assert invoke(db).order_id == db["order"]


def test_cancellation_does_not_wait_for_locked_stock(db):
    before = snapshot(db)
    with db["engine"].connect() as blocker, blocker.begin():
        blocker.execute(select(Ingredient.id).with_for_update())
        blocker.execute(select(Inventory.id).with_for_update())
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(invoke, db).result(timeout=5)
        assert result.order_id == db["order"]
    after = snapshot(db)
    for table in {"inventory", "inventory_operations", "inventory_movements", "ingredients"}:
        assert before[table] == after[table]


def test_database_clock_timestamp_is_after_order_lock_wait(db):
    pids = {}
    tag = "cancellation-clock-" + str(uuid4())
    with db["engine"].connect() as blocker, blocker.begin():
        blocker.execute(select(Order.id).where(Order.id == db["order"]).with_for_update(key_share=True))
        pids["blocker"] = blocker.scalar(text("SELECT pg_backend_pid()"))
        with ThreadPoolExecutor(max_workers=1) as pool:
            def waiting_cancel():
                with tagged_session(db, tag, pids) as s: return invoke(db, session=s)
            future = pool.submit(waiting_cancel)
            try:
                wait_for_block(db, tag, "blocker", pids)
                release_time = blocker.scalar(text("SELECT clock_timestamp()"))
            finally: blocker.commit()
            result = future.result(timeout=20)
    assert result.cancelled_at >= release_time
