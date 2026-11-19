"""One owned scratch-database flow through trusted writers and real HTTP reads.

The imported completion fixture retains its own migration, empty-schema and
cleanup checks. A stronger peer/URL guard runs before that fixture can seed.
"""
from datetime import datetime, timedelta
from decimal import Decimal
import os
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import CorsSettings
from app.main import create_legacy_development_app
from app.models import Restaurant
from app.schemas.inventory_reversal import InventoryReversalRequest
from app.schemas.inventory_waste import InventoryWasteRequest
from app.services.inventory_reversal import record_inventory_reversal
from app.services.inventory_waste import record_inventory_waste
from test_inventory_low_stock_postgres import guarded_url, verify_peer
from test_inventory_movement_history_postgres import history_auth, signing_keys
from test_order_completion_postgres import (
    db, initialize, complete, request as completion_request, snapshot, stocks,
)

ORIGIN = "http://127.0.0.1:5173"
INITIAL = {"Rice": Decimal("5000"), "Chickpeas": Decimal("3000"), "Tomato": Decimal("2000")}
CONSUMED = {"Rice": Decimal("4600"), "Chickpeas": Decimal("2800"), "Tomato": Decimal("1900")}
WASTED = {"Rice": Decimal("4474.7500"), "Chickpeas": Decimal("2800"), "Tomato": Decimal("1900")}
CONSUMPTION_DELTAS = {"Rice": Decimal("-400"), "Chickpeas": Decimal("-200"), "Tomato": Decimal("-100")}
EMPTY_PERIOD = {"start_date": "2000-01-01", "end_date": "2000-01-01"}


@pytest.fixture
def scratch_guard():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    try:
        url = guarded_url(raw)
    except ValueError:
        pytest.fail("Refusing unsafe scratch database target.", pytrace=False)
    engine = create_engine(url, hide_parameters=True, connect_args={
        "options": "-c lock_timeout=5000 -c statement_timeout=10000",
    })
    event.listen(engine, "connect", verify_peer)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            assert connection.scalar(text("SELECT current_database()")) == url.database
            assert connection.scalar(text("SHOW transaction_read_only")) == "on"
    finally:
        engine.dispose()


@pytest.fixture
def golden_db(scratch_guard, request):
    # Dynamic resolution is intentional: the guard must finish before db seeds.
    return request.getfixturevalue("db")


@pytest.fixture
def http(golden_db, monkeypatch, signing_keys):
    from app.core import database
    factory = sessionmaker(bind=golden_db["engine"], autoflush=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    runtime, headers = history_auth(golden_db, signing_keys[0])
    app = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]),
                     auth_runtime=runtime, auth_session_factory=factory)
    with TestClient(app, headers=headers) as client:
        yield SimpleNamespace(db=golden_db, factory=factory, client=client)


def sequences(engine):
    with engine.connect() as connection:
        names = connection.execute(text(
            "SELECT n.nspname, c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='S' "
            "ORDER BY n.nspname,c.relname"
        )).tuples().all()
        quote = connection.dialect.identifier_preparer.quote
        return {(schema, name): tuple(connection.exec_driver_sql(
            f"SELECT last_value,is_called FROM {quote(schema)}.{quote(name)}"
        ).one()) for schema, name in names}


def read(http, name, endpoint, period=None):
    db = http.db
    before, before_sequences = snapshot(db), sequences(db["engine"])
    statements, transactions = [], []

    def capture(connection, cursor, sql, parameters, context, executemany):
        statements.append(sql)
        if not transactions and sql.lstrip().startswith(("SELECT ingredients.", "SELECT restaurants.")):
            with connection.connection.cursor() as probe:
                probe.execute("SHOW transaction_isolation")
                isolation = probe.fetchone()[0]
                probe.execute("SHOW transaction_read_only")
                transactions.append((isolation, probe.fetchone()[0]))

    def forbidden(*args):
        raise AssertionError("HTTP inventory reads must not flush or commit")

    event.listen(db["engine"], "before_cursor_execute", capture)
    event.listen(http.factory.class_, "before_flush", forbidden)
    event.listen(http.factory.class_, "before_commit", forbidden)
    try:
        response = http.client.get(
            f'/api/v1/restaurants/{db["restaurant"]}/ingredients/{db["ingredients"][name]}/inventory/{endpoint}',
            params={"limit": 100} if endpoint == "history" else period,
            headers={"Origin": ORIGIN},
        )
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
        event.remove(http.factory.class_, "before_flush", forbidden)
        event.remove(http.factory.class_, "before_commit", forbidden)
    assert statements and all(sql.lstrip().upper().startswith(
        ("SELECT", "SET TRANSACTION READ ONLY")
    ) for sql in statements)
    assert transactions == [("repeatable read", "on")]
    assert snapshot(db) == before
    assert sequences(db["engine"]) == before_sequences
    assert db["engine"].pool.checkedout() == 0
    assert response.status_code == 200, response.text
    assert response.headers["access-control-allow-origin"] == ORIGIN
    return response.json()


def utc(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert value.endswith("Z") and parsed.utcoffset() == timedelta(0)
    return parsed


def preserved(db, baseline, previous, completed=None, affected=()):
    current = snapshot(db)
    changing = {"inventory", "inventory_operations", "inventory_movements", "orders"}
    for name in baseline.keys() - changing:
        assert current[name] == baseline[name]
    assert [row for row in current["orders"] if row.id != db["order"]] == [
        row for row in baseline["orders"] if row.id != db["order"]
    ]
    original = next(row for row in baseline["orders"] if row.id == db["order"])
    target = next(row for row in current["orders"] if row.id == db["order"])
    for field in original._mapping.keys() - {"status", "completed_at"}:
        assert target._mapping[field] == original._mapping[field]
    assert target.recorded_by_user_id is None
    assert target.status == ("open" if completed is None else "completed")
    assert target.completed_at == (None if completed is None else completed.completed_at)
    previous_inventory = {row.id: row for row in previous["inventory"]}
    assert set(previous_inventory) == {row.id for row in current["inventory"]}
    affected_ids = {db["ingredients"][name] for name in affected}
    for old, new in zip(baseline["inventory"], current["inventory"], strict=True):
        for field in old._mapping.keys() - {"quantity_on_hand", "updated_at"}:
            assert old._mapping[field] == new._mapping[field]
        if new.ingredient_id not in affected_ids:
            assert new == previous_inventory[new.id]
    for name in ("inventory_operations", "inventory_movements"):
        existing = {row.id: row for row in current[name]}
        assert all(existing[row.id] == row for row in previous[name])
    return current


def assert_reads(http, balances, expected, period, timezone_name, waste_count=0, reversed_count=0):
    """Expected movement membership/deltas come from this scenario, not calculators."""
    db = http.db
    saved = snapshot(db)
    operations = {row.id: row for row in saved["inventory_operations"]}
    inventory = {row.ingredient_id: row for row in saved["inventory"]}
    for name, amount in balances.items():
        ingredient = db["ingredients"][name]
        history = read(http, name, "history")
        report = read(http, name, "waste", period)
        assert (history["restaurant_id"], history["ingredient_id"], history["name"]) == (
            db["restaurant"], ingredient, name,
        )
        assert history["unit"] == report["unit"] == "grams"
        assert history["is_active"] is report["is_active"] is True
        assert (report["restaurant_id"], report["ingredient_id"], report["name"]) == (
            db["restaurant"], ingredient, name,
        )
        assert report["timezone"] == timezone_name
        assert {key: report[key] for key in period} == period
        assert report["calculation_basis"] == "recorded_gross_waste_before_corrections"
        summary = history["reconciliation"]
        assert report["reconciliation"] == summary
        assert summary["quantity_on_hand"] == format(amount, ".4f")
        assert utc(summary["stock_updated_at"]) == inventory[ingredient].updated_at
        entries = expected[name]
        assert summary["movement_count"] == len(entries)
        assert history["limit"] == 100 and history["next_before_movement_id"] is None
        assert len(history["movements"]) == len(entries)
        assert summary["status"] == ("reconciled" if entries else "uninitialized")
        assert summary["ledger_quantity"] == (format(amount, ".4f") if entries else None)
        assert summary["difference"] == ("0.0000" if entries else None)
        opening = next((op for op, kind, delta in entries if kind == "opening"), None)
        assert summary["opening_operation_id"] == opening
        assert {(row["operation_id"], row["kind"], Decimal(row["quantity_delta"]))
                for row in history["movements"]} == set(entries)
        for row in history["movements"]:
            op = operations[row["operation_id"]]
            movement = next(item for item in saved["inventory_movements"] if item.id == row["movement_id"])
            assert (movement.restaurant_id, movement.ingredient_id, movement.operation_id) == (
                db["restaurant"], ingredient, op.id,
            )
            assert op.restaurant_id == db["restaurant"] and op.recorded_by_user_id == db["actor"]
            assert row["unit"] == movement.unit == "grams"
            assert row["is_opening"] == movement.is_opening == (row["kind"] == "opening")
            assert row["reason"] == op.reason
            assert utc(row["operation_recorded_at"]) == op.created_at
            assert row["order_id"] == op.order_id == (db["order"] if op.kind == "order_consumption" else None)
            assert row["reverses_operation_id"] == op.reverses_operation_id
            assert row["quantity_delta"] == format(movement.quantity_delta, ".4f")
        assert report["coverage"] == ("recorded_entries_only" if entries else "ledger_unavailable")
        assert report["opening_recorded_at"] == (
            next(row["operation_recorded_at"] for row in history["movements"] if row["is_opening"])
            if entries else None
        )
        count = waste_count if name == "Rice" else 0
        assert report["gross_recorded_waste_quantity"] == (
            ("125.2500" if count else "0.0000") if entries else None
        )
        assert report["qualifying_waste_operation_count"] == count
        assert report["reversed_qualifying_waste_count"] == (reversed_count if name == "Rice" else 0)


def writer(db, service, value):
    with Session(db["engine"]) as session:
        return service(session, db["restaurant"], db["actor"], value)


def retry_unchanged(db, action, original):
    before = snapshot(db)
    # Claims may advance PostgreSQL sequences even when no business row changes.
    assert action() == original
    assert snapshot(db) == before


def test_inventory_golden_flow_completion_waste_reversal_and_real_reads(http):
    db = http.db
    baseline = snapshot(db)
    assert stocks(db) == INITIAL
    actor = next(row for row in baseline["users"] if row.id == db["actor"])
    assert actor.restaurant_id == db["restaurant"] and actor.is_active and actor.role == "manager"
    lines = [row for row in baseline["order_items"] if row.order_id == db["order"]]
    assert {(row.menu_item_id, row.quantity, row.sale_price) for row in lines} == {
        (db["menus"]["Rice and Chickpea Bowl"], 2, Decimal("12.00")),
        (db["menus"]["Rice Side"], 1, Decimal("4.00")),
    }
    assert len(lines) == 2 and sum(row.quantity * row.sale_price for row in lines) == Decimal("28.00")
    assert baseline["inventory_operations"] == baseline["inventory_movements"] == []
    with db["engine"].connect() as connection:
        timezone_name = connection.scalar(select(Restaurant.timezone).where(Restaurant.id == db["restaurant"]))
    expected = {name: [] for name in INITIAL}
    assert_reads(http, INITIAL, expected, EMPTY_PERIOD, timezone_name)

    initialize(db)
    current = preserved(db, baseline, baseline)
    assert stocks(db) == INITIAL
    assert len(current["inventory_operations"]) == len(current["inventory_movements"]) == 3
    openings = {row.ingredient_id: row.operation_id for row in current["inventory_movements"]}
    for name, amount in INITIAL.items():
        expected[name].append((openings[db["ingredients"][name]], "opening", amount))
    assert_reads(http, INITIAL, expected, EMPTY_PERIOD, timezone_name)

    value = completion_request(db)
    completion = complete(db, value)
    assert completion.restaurant_id == db["restaurant"] and completion.order_id == db["order"]
    assert completion.completed_at.utcoffset() == timedelta(0)
    assert completion.created_at.utcoffset() == timedelta(0)
    assert {(row.ingredient_id, row.quantity_delta, row.unit) for row in completion.movements} == {
        (db["ingredients"][name], delta, "grams") for name, delta in CONSUMPTION_DELTAS.items()
    }
    current = preserved(db, baseline, current, completion, affected=INITIAL)
    assert stocks(db) == CONSUMED
    for name, delta in CONSUMPTION_DELTAS.items():
        expected[name].append((completion.operation_id, "order_consumption", delta))
    retry_unchanged(db, lambda: complete(db, value), completion)
    assert_reads(http, CONSUMED, expected, EMPTY_PERIOD, timezone_name)

    waste_value = InventoryWasteRequest(ingredient_id=db["ingredients"]["Rice"], idempotency_key=uuid4(),
        quantity=Decimal("125.2500"), unit="grams", reason="Reviewed synthetic golden-flow waste")
    waste = writer(db, record_inventory_waste, waste_value)
    assert (waste.restaurant_id, waste.ingredient_id, waste.quantity_wasted, waste.unit) == (
        db["restaurant"], db["ingredients"]["Rice"], Decimal("125.2500"), "grams",
    )
    assert waste.created_at.utcoffset() is not None
    day = waste.created_at.astimezone(ZoneInfo(timezone_name)).date().isoformat()
    period = {"start_date": day, "end_date": day}
    expected["Rice"].append((waste.operation_id, "waste", Decimal("-125.2500")))
    current = preserved(db, baseline, current, completion, affected=("Rice",))
    assert stocks(db) == WASTED
    retry_unchanged(db, lambda: writer(db, record_inventory_waste, waste_value), waste)
    retry_unchanged(db, lambda: complete(db, value), completion)
    assert_reads(http, WASTED, expected, period, timezone_name, waste_count=1)

    reversal_value = InventoryReversalRequest(original_operation_id=waste.operation_id,
        idempotency_key=uuid4(), reason="Reviewed synthetic golden-flow waste correction")
    reversal = writer(db, record_inventory_reversal, reversal_value)
    assert (reversal.restaurant_id, reversal.ingredient_id, reversal.original_operation_id,
            reversal.quantity_delta, reversal.unit) == (
        db["restaurant"], db["ingredients"]["Rice"], waste.operation_id, Decimal("125.2500"), "grams",
    )
    assert reversal.created_at.utcoffset() is not None
    expected["Rice"].append((reversal.operation_id, "reversal", Decimal("125.2500")))
    current = preserved(db, baseline, current, completion, affected=("Rice",))
    assert stocks(db) == CONSUMED
    retry_unchanged(db, lambda: writer(db, record_inventory_reversal, reversal_value), reversal)
    retry_unchanged(db, lambda: writer(db, record_inventory_waste, waste_value), waste)
    retry_unchanged(db, lambda: complete(db, value), completion)
    assert_reads(http, CONSUMED, expected, period, timezone_name, waste_count=1, reversed_count=1)
    final = preserved(db, baseline, current, completion)
    assert len(final["inventory_operations"]) == 6 and len(final["inventory_movements"]) == 8
    operations = {row.id: row for row in final["inventory_operations"]}
    assert set(operations) == {op for entries in expected.values() for op, kind, delta in entries}
    assert operations[completion.operation_id].idempotency_key == value.idempotency_key
    assert operations[waste.operation_id].idempotency_key == waste_value.idempotency_key
    assert operations[reversal.operation_id].idempotency_key == reversal_value.idempotency_key
    assert operations[reversal.operation_id].reverses_operation_id == waste.operation_id
    assert all(op.reverses_operation_id is None for op in operations.values() if op.id != reversal.operation_id)
    for result, original_request in ((completion, value), (waste, waste_value), (reversal, reversal_value)):
        assert operations[result.operation_id].created_at == result.created_at
        assert operations[result.operation_id].reason == original_request.reason
    saved_movements = {row.id: row for row in final["inventory_movements"]}
    for movement in completion.movements:
        saved = saved_movements[movement.movement_id]
        assert (saved.operation_id, saved.ingredient_id, saved.quantity_delta, saved.unit) == (
            completion.operation_id, movement.ingredient_id, movement.quantity_delta, "grams",
        )
    assert next(row for row in final["inventory_movements"] if row.id == waste.movement_id).quantity_delta == Decimal("-125.2500")
    assert next(row for row in final["inventory_movements"] if row.id == reversal.movement_id).quantity_delta == Decimal("125.2500")
