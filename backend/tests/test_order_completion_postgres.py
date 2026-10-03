"""Atomic completion against a guarded empty local scratch PostgreSQL database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext
import os
from pathlib import Path
from threading import Barrier, Event
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import create_engine, delete, event, func, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import (
    Base, Ingredient, Inventory, InventoryMovement, InventoryOperation, MenuItem,
    Order, OrderItem, RecipeItem, Restaurant, User,
)
from app.schemas import OrderCompletionRequest
from app.schemas.inventory_opening import InventoryOpeningRequest
from app.seed import seed_demo
from app.services.inventory_opening import record_inventory_opening
from app.services.inventory_reconciliation import reconcile_inventory
from app.services.order_completion import OrderCompletionError, record_order_completion


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    url = make_url(raw)
    if (
        url.get_backend_name() != "postgresql" or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")
    ):
        pytest.fail("Refusing non-local/non-scratch database.", pytrace=False)
    head = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))).get_current_head()
    engine = create_engine(url, hide_parameters=True, connect_args={
        "options": "-c lock_timeout=5000 -c statement_timeout=10000",
    })
    safe = False
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == url.database
            assert c.scalar(text("SELECT version_num FROM alembic_version")) == head
            assert set(inspect(c).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)
        safe = True
        with Session(engine) as s, s.begin():
            seed_demo(s)
        with engine.begin() as c:
            restaurant = c.scalar(select(Restaurant.id))
            actor = c.scalar(select(User.id))
            order = c.scalar(select(Order.id).where(Order.status == "open"))
            menus = dict(c.execute(select(MenuItem.name, MenuItem.id)).tuples().all())
            ingredients = dict(c.execute(select(Ingredient.name, Ingredient.id)).tuples().all())
            c.execute(update(OrderItem).where(OrderItem.order_id == order).values(quantity=2))
            c.execute(insert(OrderItem).values(
                restaurant_id=restaurant, order_id=order, menu_item_id=menus["Rice Side"],
                quantity=1, sale_price=Decimal("4.00"),
            ))
        yield dict(engine=engine, restaurant=restaurant, actor=actor, order=order,
                   menus=menus, ingredients=ingredients, key=uuid4())
    finally:
        if safe:
            with engine.begin() as c:
                assert c.scalar(text("SELECT current_database()")) == url.database
                for t in reversed(Base.metadata.sorted_tables): c.execute(delete(t))
        engine.dispose()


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


@pytest.fixture
def ready(db):
    initialize(db)
    return db


def request(db, **changes):
    return OrderCompletionRequest(order_id=db["order"], idempotency_key=db["key"],
                                  reason="Reviewed completion").model_copy(update=changes)


def complete(db, value=None, actor=None, restaurant=None):
    with Session(db["engine"]) as s:
        return record_order_completion(
            s, db["restaurant"] if restaurant is None else restaurant,
            db["actor"] if actor is None else actor, value or request(db),
        )


def snapshot(db):
    with db["engine"].connect() as c:
        return {t.name: list(c.execute(select(t).order_by(t.c.id)).tuples())
                for t in Base.metadata.sorted_tables}


def stocks(db):
    with db["engine"].connect() as c:
        return dict(c.execute(select(Ingredient.name, Inventory.quantity_on_hand)
                              .join(Inventory, Inventory.ingredient_id == Ingredient.id)).tuples().all())


def reject(db, code, action):
    before = snapshot(db)
    with pytest.raises(OrderCompletionError) as error: action()
    assert error.value.code == code
    assert snapshot(db) == before


def assert_reconciled(db):
    for id in db["ingredients"].values():
        with Session(db["engine"]) as s:
            assert reconcile_inventory(s, db["restaurant"], id).status == "reconciled"


def new_order(db, quantity=2):
    with db["engine"].begin() as c:
        id = c.scalar(insert(Order).values(restaurant_id=db["restaurant"], status="open").returning(Order.id))
        c.execute(insert(OrderItem).values(
            restaurant_id=db["restaurant"], order_id=id,
            menu_item_id=db["menus"]["Rice and Chickpea Bowl"], quantity=quantity,
            sale_price=Decimal("11.50"),
        ))
        return id


def test_golden_atomic_completion_one_commit_and_preserved_attribution(ready):
    db = ready
    before = snapshot(db)
    commits = []
    with Session(db["engine"]) as s:
        event.listen(s, "after_commit", lambda unused: commits.append(True))
        result = record_order_completion(s, db["restaurant"], db["actor"], request(db))
        assert not s.in_transaction()
    assert commits == [True]
    assert stocks(db) == {"Rice": Decimal("4600"), "Chickpeas": Decimal("2800"), "Tomato": Decimal("1900")}
    after = snapshot(db)
    for name in before.keys() - {"orders", "inventory", "inventory_operations", "inventory_movements"}:
        assert before[name] == after[name]
    assert [r for r in before["orders"] if r.id != db["order"]] == [r for r in after["orders"] if r.id != db["order"]]
    order = next(r for r in after["orders"] if r.id == db["order"])
    assert order.status == "completed" and order.completed_at == result.completed_at
    assert order.recorded_by_user_id is None
    assert result.completed_at.utcoffset() is not None
    assert result.created_at <= result.completed_at
    assert [m.quantity_delta for m in result.movements] == [Decimal("-400"), Decimal("-200"), Decimal("-100")]
    op = next(r for r in after["inventory_operations"] if r.id == result.operation_id)
    assert op.kind == "order_consumption" and op.order_id == db["order"] and op.recorded_by_user_id == db["actor"]
    assert len(after["inventory_operations"]) == 4 and len(after["inventory_movements"]) == 6
    assert_reconciled(db)


def test_replay_after_recipe_removal_inactivation_and_later_stock_use(ready):
    db = ready; first = complete(db)
    with db["engine"].begin() as c:
        c.execute(delete(RecipeItem))
        c.execute(update(MenuItem).values(is_active=False))
        c.execute(update(Ingredient).values(is_active=False))
    from app.schemas.inventory_waste import InventoryWasteRequest
    from app.services.inventory_waste import record_inventory_waste
    with Session(db["engine"]) as s:
        record_inventory_waste(s, db["restaurant"], db["actor"], InventoryWasteRequest(
            ingredient_id=db["ingredients"]["Rice"], idempotency_key=uuid4(),
            quantity="4599", unit="grams", reason="Later synthetic waste",
        ))
    before = snapshot(db)
    assert complete(db) == first
    assert snapshot(db) == before
    assert stocks(db)["Rice"] == Decimal("1")


@pytest.mark.parametrize("change", ["reason", "order", "actor"])
def test_retry_content_or_context_conflicts(ready, change):
    db = ready; complete(db)
    if change == "reason": action = lambda: complete(db, request(db, reason="Changed"))
    elif change == "order":
        other = new_order(db); action = lambda: complete(db, request(db, order_id=other))
    else:
        with db["engine"].begin() as c:
            actor = c.scalar(insert(User).values(
                restaurant_id=db["restaurant"], name="Other", email="other@example.test",
                role="owner", is_active=True,
            ).returning(User.id))
        action = lambda: complete(db, actor=actor)
    reject(db, "idempotency_conflict", action)


def test_different_key_cannot_complete_same_order_twice(ready):
    complete(ready)
    reject(ready, "already_consumed", lambda: complete(ready, request(ready, idempotency_key=uuid4())))


def test_opening_key_is_not_a_completion_key(ready):
    with ready["engine"].connect() as c:
        key = c.scalar(select(InventoryOperation.idempotency_key).limit(1))
    reject(ready, "idempotency_conflict", lambda: complete(ready, request(ready, idempotency_key=key)))


@pytest.mark.parametrize("retry", [False, True])
@pytest.mark.parametrize("change", [{"is_active": False}, {"role": "staff"}])
def test_actor_eligibility_checked_on_new_and_retry(ready, retry, change):
    if retry: complete(ready)
    with ready["engine"].begin() as c:
        c.execute(update(User).where(User.id == ready["actor"]).values(**change))
    reject(ready, "actor_not_eligible", lambda: complete(ready))


def test_owner_can_complete(ready):
    with ready["engine"].begin() as c: c.execute(update(User).values(role="owner"))
    assert complete(ready).order_id == ready["order"]


@pytest.mark.parametrize("field", ["actor", "restaurant", "order"])
def test_missing_context_or_order_rejected(ready, field):
    if field == "order":
        reject(ready, "order_not_found", lambda: complete(ready, request(ready, order_id=2147483647)))
    else:
        reject(ready, "actor_not_eligible", lambda: complete(ready, **{field:2147483647}))


@pytest.mark.parametrize("case", ["legacy_completed", "cancelled", "timestamp", "empty"])
def test_order_state_is_not_repaired(ready, case):
    db = ready
    with db["engine"].begin() as c:
        if case == "legacy_completed":
            id = c.scalar(select(Order.id).where(Order.status == "completed"))
            db["order"] = id
        elif case == "cancelled": c.execute(update(Order).where(Order.id == db["order"]).values(status="cancelled"))
        elif case == "timestamp": c.execute(update(Order).where(Order.id == db["order"]).values(completed_at=func.now()))
        else: c.execute(delete(OrderItem).where(OrderItem.order_id == db["order"]))
    reject(db, "empty_order" if case == "empty" else "order_not_open", lambda: complete(db))


@pytest.mark.parametrize("case", ["unknown", "uninitialized"])
def test_stock_readiness_is_required(db, case):
    if case == "unknown":
        with db["engine"].begin() as c:
            c.execute(delete(Inventory).where(Inventory.ingredient_id == db["ingredients"]["Tomato"]))
    reject(db, "unknown_stock" if case == "unknown" else "stock_not_initialized", lambda: complete(db))


def test_one_insufficient_ingredient_rolls_back_everything(db):
    with db["engine"].begin() as c:
        c.execute(update(Inventory).where(Inventory.ingredient_id == db["ingredients"]["Tomato"])
                  .values(quantity_on_hand=Decimal("99.9999")))
    initialize(db)
    reject(db, "insufficient_stock", lambda: complete(db))


@pytest.mark.parametrize("case", ["menu", "ingredient", "recipe"])
def test_new_completion_rejects_inactive_or_missing_recipe(ready, case):
    with ready["engine"].begin() as c:
        if case == "menu": c.execute(update(MenuItem).values(is_active=False))
        elif case == "ingredient": c.execute(update(Ingredient).values(is_active=False))
        else: c.execute(delete(RecipeItem))
    code = {"menu":"menu_inactive","ingredient":"ingredient_inactive","recipe":"recipe_incomplete"}[case]
    reject(ready, code, lambda: complete(ready))


@pytest.mark.parametrize("retry", [False, True])
def test_ledger_discrepancy_rejects_without_repair(ready, retry):
    if retry: complete(ready)
    with ready["engine"].begin() as c:
        c.execute(update(Inventory).where(Inventory.ingredient_id == ready["ingredients"]["Rice"])
                  .values(quantity_on_hand=Decimal("1")))
    reject(ready, "reconciliation_failed", lambda: complete(ready))


@pytest.mark.parametrize("case", ["missing", "positive", "scope", "order_state"])
def test_replay_detects_corrupt_saved_evidence(ready, case):
    db = ready; first = complete(db)
    with db["engine"].begin() as c:
        if case == "missing": c.execute(delete(InventoryMovement).where(InventoryMovement.operation_id == first.operation_id))
        elif case == "positive": c.execute(update(InventoryMovement).where(InventoryMovement.id == first.movements[0].movement_id).values(quantity_delta=Decimal("1")))
        elif case == "scope":
            # Ordinary child FK permits wrong order-item scope; new operations
            # validate it, but replay uses immutable movements, not current lines.
            c.execute(update(Ingredient).where(Ingredient.id == first.movements[0].ingredient_id).values(unit="kg"))
        else: c.execute(update(Order).where(Order.id == db["order"]).values(status="open", completed_at=None))
    reject(db, "unit_mismatch" if case == "scope" else
           "completion_history_inconsistent",
           lambda: complete(db))


@pytest.mark.parametrize("point", ["movement", "balance", "order", "commit"])
def test_injected_failure_rolls_back_and_request_can_retry(ready, point):
    db = ready; before = snapshot(db)
    def fail_after(conn, cursor, statement, params, context, many):
        prefix = {"movement":"INSERT INTO inventory_movements", "balance":"UPDATE inventory ", "order":"UPDATE orders "}
        if statement.lstrip().startswith(prefix[point]): raise RuntimeError("Injected completion failure")
    def fail_commit(s): raise RuntimeError("Injected completion failure")
    with Session(db["engine"]) as s:
        target,name,callback = (s,"before_commit",fail_commit) if point=="commit" else (db["engine"],"after_cursor_execute",fail_after)
        event.listen(target,name,callback)
        try:
            with pytest.raises(RuntimeError,match="Injected completion failure"):
                record_order_completion(s,db["restaurant"],db["actor"],request(db))
            assert not s.in_transaction()
        finally: event.remove(target,name,callback)
    assert snapshot(db) == before
    assert complete(db).order_id == db["order"]


def test_post_write_reconciliation_failure_rolls_back(ready, monkeypatch):
    import app.services.order_completion as service
    original = service.update_completion_balance
    def corrupt(s, id, quantity): return original(s, id, quantity+Decimal("1"))
    monkeypatch.setattr(service, "update_completion_balance", corrupt)
    reject(ready, "reconciliation_failed", lambda: complete(ready))


@pytest.mark.parametrize("pending", [False, True])
def test_caller_transaction_or_pending_work_is_not_committed(ready, pending):
    before = snapshot(ready)
    with Session(ready["engine"]) as s:
        if pending: s.add(Restaurant(name="Pending", currency="USD", timezone="UTC"))
        else: s.begin()
        with pytest.raises(OrderCompletionError,match="fresh_session_required"):
            record_order_completion(s,ready["restaurant"],ready["actor"],request(ready))
        s.rollback()
    assert snapshot(ready) == before


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ"])
def test_unsupported_isolation_rejected(ready, isolation):
    before = snapshot(ready)
    with Session(ready["engine"].execution_options(isolation_level=isolation)) as s:
        with pytest.raises(OrderCompletionError,match="read_committed_transaction_required"):
            record_order_completion(s,ready["restaurant"],ready["actor"],request(ready))
    assert snapshot(ready) == before


def test_connection_bound_session_rejected(ready):
    with ready["engine"].connect() as c,c.begin():
        with Session(c) as s:
            with pytest.raises(OrderCompletionError,match="engine_bound_session_required"):
                record_order_completion(s,ready["restaurant"],ready["actor"],request(ready))
        assert c.in_transaction()


def test_bypassed_request_rejected_before_queries(ready):
    calls=[]
    def capture(*a): calls.append(True)
    event.listen(ready["engine"],"before_cursor_execute",capture)
    try:
        with pytest.raises(ValidationError): complete(ready,request(ready,order_id=True))
    finally: event.remove(ready["engine"],"before_cursor_execute",capture)
    assert not calls


@pytest.mark.parametrize("race", ["same_key","different_keys","different_reason","different_order_same_key","different_orders"])
def test_concurrent_completions_are_repeat_safe(ready,race):
    db=ready; first=request(db);other=first
    if race=="different_keys":other=request(db,idempotency_key=uuid4())
    if race=="different_reason":other=request(db,reason="Changed")
    if race in {"different_order_same_key","different_orders"}:
        other=request(db,order_id=new_order(db),idempotency_key=uuid4() if race=="different_orders" else db["key"])
    barrier=Barrier(2,timeout=5)
    def attempt(value):
        barrier.wait()
        try:return complete(db,value)
        except OrderCompletionError as e:return e.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(attempt,r) for r in [first,other]]
        results=[f.result(timeout=20) for f in futures]
    successes=[r for r in results if not isinstance(r,str)]
    errors=[r for r in results if isinstance(r,str)]
    if race=="same_key":
        assert len(successes)==2 and successes[0]==successes[1] and not errors
    elif race=="different_orders":assert len(successes)==2 and not errors
    else:
        assert len(successes)==1
        assert errors==["already_consumed" if race=="different_keys" else "idempotency_conflict"]
    unique={r.operation_id:r for r in successes}
    deltas={id:Decimal("0") for id in db["ingredients"].values()}
    for r in unique.values():
        for m in r.movements:deltas[m.ingredient_id]+=m.quantity_delta
    original={"Rice":Decimal("5000"),"Chickpeas":Decimal("3000"),"Tomato":Decimal("2000")}
    assert stocks(db)=={name:quantity+deltas[db["ingredients"][name]] for name,quantity in original.items()}
    assert_reconciled(db)


def test_competing_orders_cannot_overdraw_stock(db):
    with db["engine"].begin() as c:
        c.execute(update(Inventory).where(Inventory.ingredient_id==db["ingredients"]["Rice"]).values(quantity_on_hand=Decimal("500")))
    initialize(db);other=new_order(db)
    barrier=Barrier(2,timeout=5)
    def attempt(value):
        barrier.wait()
        try:return complete(db,value)
        except OrderCompletionError as e:return e.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        fs=[pool.submit(attempt,r) for r in [request(db),request(db,order_id=other,idempotency_key=uuid4())]]
        result=[f.result(timeout=20) for f in fs]
    assert sum(isinstance(r,str) for r in result)==1
    assert "insufficient_stock" in result
    assert_reconciled(db)


@pytest.mark.parametrize("kind", ["receipt","waste","adjustment"])
def test_completion_and_other_stock_writers_do_not_lose_updates(ready,kind):
    from app.schemas.inventory_receipt import InventoryReceiptRequest
    from app.schemas.inventory_waste import InventoryWasteRequest
    from app.schemas.inventory_adjustment import InventoryAdjustmentRequest
    from app.services.inventory_receipt import record_inventory_receipt
    from app.services.inventory_waste import record_inventory_waste
    from app.services.inventory_adjustment import record_inventory_adjustment
    db=ready;barrier=Barrier(2,timeout=5)
    schema,service={"receipt":(InventoryReceiptRequest,record_inventory_receipt),
                    "waste":(InventoryWasteRequest,record_inventory_waste),
                    "adjustment":(InventoryAdjustmentRequest,record_inventory_adjustment)}[kind]
    def other():
        barrier.wait()
        value=dict(ingredient_id=db["ingredients"]["Rice"],idempotency_key=uuid4(),unit="grams",reason="Concurrent synthetic")
        value["quantity_delta" if kind=="adjustment" else "quantity"]="2"
        with Session(db["engine"]) as s:return service(s,db["restaurant"],db["actor"],schema(**value))
    def completion():barrier.wait();return complete(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        fs=[pool.submit(other),pool.submit(completion)]
        results=[f.result(timeout=20) for f in fs]
    assert results[0].operation_id!=results[1].operation_id
    assert stocks(db)["Rice"]==Decimal("4600")+(-2 if kind=="waste" else 2)
    assert_reconciled(db)


def test_low_decimal_context_and_replay_are_exact(ready):
    with localcontext() as ctx:
        ctx.prec=2;ctx.traps[Inexact]=True
        result=complete(ready)
        assert complete(ready)==result
    assert stocks(ready)["Rice"]==Decimal("4600")


@pytest.mark.parametrize("target", ["line","recipe"])
def test_compatible_parent_edit_is_seen_after_lock_wait(ready,target):
    db=ready
    locked=Event();release=Event();started=Event()
    def edit():
        with db["engine"].begin() as c:
            if target=="line":
                c.execute(select(Order.id).where(Order.id==db["order"]).with_for_update(key_share=True))
                c.execute(update(OrderItem).where(OrderItem.order_id==db["order"],
                    OrderItem.menu_item_id==db["menus"]["Rice and Chickpea Bowl"]).values(quantity=3))
            else:
                c.execute(select(MenuItem.id).where(MenuItem.id==db["menus"]["Rice and Chickpea Bowl"]).with_for_update())
                c.execute(update(RecipeItem).where(RecipeItem.menu_item_id==db["menus"]["Rice and Chickpea Bowl"],
                    RecipeItem.ingredient_id==db["ingredients"]["Rice"]).values(quantity_required=Decimal("200")))
            locked.set();assert release.wait(5)
    def run():
        assert locked.wait(5);started.set();return complete(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        editing=pool.submit(edit);completion=pool.submit(run)
        assert started.wait(5);release.set()
        editing.result(timeout=20);completion.result(timeout=20)
    assert stocks(db)["Rice"]==Decimal("4450" if target=="line" else "4500")
    assert_reconciled(db)


@pytest.mark.parametrize("target,code", [
    ("line", "order_items_inconsistent"), ("recipe", "recipe_data_inconsistent"),
    ("menu", "menu_items_inconsistent"), ("ingredient", "ingredient_not_found"),
    ("balance", "stock_ownership_inconsistent"),
])
def test_foreign_scoped_children_are_rejected_not_filtered(db, target, code):
    with db["engine"].begin() as c:
        foreign = c.scalar(insert(Restaurant).values(
            name="Other synthetic restaurant", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        if target == "line":
            c.execute(update(OrderItem).where(OrderItem.order_id == db["order"]).values(restaurant_id=foreign))
        elif target == "recipe":
            c.execute(update(RecipeItem).where(RecipeItem.menu_item_id == db["menus"]["Rice Side"]).values(restaurant_id=foreign))
        elif target == "menu":
            c.execute(update(MenuItem).where(MenuItem.id == db["menus"]["Rice Side"]).values(restaurant_id=foreign))
        elif target == "ingredient":
            c.execute(update(Ingredient).where(Ingredient.id == db["ingredients"]["Tomato"]).values(restaurant_id=foreign))
        else:
            c.execute(update(Inventory).where(Inventory.ingredient_id == db["ingredients"]["Rice"]).values(restaurant_id=foreign))
    reject(db, code, lambda: complete(db))


def test_foreign_order_is_not_completed(ready):
    with ready["engine"].begin() as c:
        foreign = c.scalar(insert(Restaurant).values(
            name="Other synthetic restaurant", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        order_id = c.scalar(insert(Order).values(
            restaurant_id=foreign, status="open",
        ).returning(Order.id))
    reject(ready, "order_not_found", lambda: complete(ready, request(ready, order_id=order_id)))


def test_foreign_active_owner_is_not_authorized(ready):
    with ready["engine"].begin() as c:
        foreign = c.scalar(insert(Restaurant).values(
            name="Other synthetic restaurant", currency="USD", timezone="UTC",
        ).returning(Restaurant.id))
        actor_id = c.scalar(insert(User).values(
            restaurant_id=foreign, name="Other owner", email="other@example.test",
            role="owner", is_active=True,
        ).returning(User.id))
    reject(ready, "actor_not_eligible", lambda: complete(ready, actor=actor_id))


def test_completed_order_is_reported_on_completion_local_day_without_further_deductions(ready):
    from zoneinfo import ZoneInfo
    from app.schemas import DashboardSummaryQuery
    from app.services.dashboard_summary import get_dashboard_summary
    from app.services.ingredient_consumption import get_ingredient_consumption
    db = ready
    # Keep the legacy fixture outside the current completion period.
    with db["engine"].begin() as c:
        c.execute(update(Order).where(Order.status == "completed").values(
            completed_at=datetime(2000, 1, 1, tzinfo=timezone.utc),
        ))
    completed = complete(db)
    local_day = completed.completed_at.astimezone(ZoneInfo("America/Los_Angeles")).date()
    period = DashboardSummaryQuery(start_date=local_day, end_date=local_day)
    before = snapshot(db)
    with Session(db["engine"]) as s:
        sales = get_dashboard_summary(s, db["restaurant"], period)
        usage = get_ingredient_consumption(s, db["restaurant"], period)
    assert sales.completed_order_count == 1
    assert sales.sales_revenue == Decimal("28.00")
    assert [r.estimated_quantity for r in usage.ingredients] == [
        Decimal("400"), Decimal("200"), Decimal("100"),
    ]
    assert snapshot(db) == before
    assert completed.completed_at != datetime(2026, 1, 15, 19, tzinfo=timezone.utc)


def test_completion_and_non_order_reversal_preserve_balances(ready):
    from app.schemas import InventoryReceiptRequest, InventoryReversalRequest
    from app.services.inventory_receipt import record_inventory_receipt
    from app.services.inventory_reversal import record_inventory_reversal
    db = ready
    with Session(db["engine"]) as s:
        receipt = record_inventory_receipt(s, db["restaurant"], db["actor"], InventoryReceiptRequest(
            ingredient_id=db["ingredients"]["Rice"], idempotency_key=uuid4(),
            quantity="2", unit="grams", reason="Synthetic receipt before reversal",
        ))
    barrier = Barrier(2, timeout=5)
    def reverse():
        barrier.wait()
        with Session(db["engine"]) as s:
            return record_inventory_reversal(s, db["restaurant"], db["actor"], InventoryReversalRequest(
                original_operation_id=receipt.operation_id, idempotency_key=uuid4(),
                reason="Reviewed synthetic return",
            ))
    def completion():
        barrier.wait()
        return complete(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(reverse), pool.submit(completion)]
        for future in futures: future.result(timeout=20)
    assert stocks(db)["Rice"] == Decimal("4600")
    assert_reconciled(db)


def test_current_reversal_service_still_rejects_order_consumption(ready):
    from app.schemas import InventoryReversalRequest
    from app.services.inventory_reversal import InventoryReversalError, record_inventory_reversal
    result = complete(ready)
    before = snapshot(ready)
    with Session(ready["engine"]) as s:
        with pytest.raises(InventoryReversalError, match="original_operation_not_eligible"):
            record_inventory_reversal(s, ready["restaurant"], ready["actor"], InventoryReversalRequest(
                original_operation_id=result.operation_id, idempotency_key=uuid4(),
                reason="Unsupported order reversal",
            ))
    assert snapshot(ready) == before


def test_exact_depletion_and_replay(db):
    with db["engine"].begin() as c:
        for name, amount in [("Rice", "400"), ("Chickpeas", "200"), ("Tomato", "100")]:
            c.execute(update(Inventory).where(Inventory.ingredient_id == db["ingredients"][name])
                      .values(quantity_on_hand=Decimal(amount)))
    initialize(db)
    result = complete(db)
    assert all(q == 0 for q in stocks(db).values())
    assert complete(db) == result
    assert_reconciled(db)


def test_lock_timeout_rolls_back_with_safe_retry_code(ready):
    before=snapshot(ready)
    with ready["engine"].connect() as blocker,blocker.begin():
        blocker.execute(select(Ingredient.id).where(
            Ingredient.id==ready["ingredients"]["Rice"],
        ).with_for_update())
        with pytest.raises(OrderCompletionError,match="transaction_retry_required"):
            complete(ready)
    assert snapshot(ready)==before
    assert complete(ready).order_id==ready["order"]
