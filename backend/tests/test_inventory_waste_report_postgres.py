"""Read-only reports in an owned migrated scratch database; all records synthetic."""
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import CorsSettings
from app.main import create_legacy_development_app
from app.models import Ingredient, Inventory, InventoryMovement, InventoryOperation, Restaurant
from app.schemas.inventory_reversal import InventoryReversalRequest
from app.schemas.inventory_waste import InventoryWasteRequest
from app.schemas.inventory_waste_report import InventoryWasteReportQuery
from app.services.inventory_reversal import record_inventory_reversal
from app.services.inventory_waste import record_inventory_waste
from app.services import inventory_waste_report as service
from test_inventory_reconciliation_postgres import opening_db, open_balance
from test_inventory_low_stock_postgres import snapshot as full_snapshot
from test_inventory_movement_history_postgres import sequences

PERIOD = {"start_date":"2026-01-15","end_date":"2026-01-15"}
ORIGIN = "http://127.0.0.1:5173"
STAMP = datetime(2026,1,15,18,tzinfo=timezone.utc)


@pytest.fixture
def http(opening_db, monkeypatch):
    from app.core import database
    factory = sessionmaker(bind=opening_db["engine"])
    monkeypatch.setattr(database,"SessionLocal",factory)
    app = create_legacy_development_app(CorsSettings(_env_file=None,cors_allowed_origins=[ORIGIN]))
    with TestClient(app) as client:
        yield SimpleNamespace(db=opening_db,factory=factory,client=client)


def path(http, restaurant_id=None, ingredient_id=None):
    db=http.db
    return f'/api/v1/restaurants/{restaurant_id or db["restaurant"]}/ingredients/{ingredient_id or db["request"].ingredient_id}/inventory/waste'


def stamp(db, operation_id, value=STAMP):
    # Test-fixture timestamp only; no product backdating API is introduced.
    with db["engine"].begin() as c:
        c.execute(update(InventoryOperation).where(InventoryOperation.id==operation_id).values(created_at=value))


def snapshot(db):
    return full_snapshot(db["engine"])


def waste(db, quantity="1.2500", key=None, recorded_at=STAMP):
    request=InventoryWasteRequest(ingredient_id=db["request"].ingredient_id,
        idempotency_key=key or uuid4(),quantity=quantity,unit=db["request"].expected_unit,reason="Synthetic waste fixture")
    with Session(db["engine"]) as session:
        result=record_inventory_waste(session,db["restaurant"],db["actor"],request)
    if recorded_at is not None:
        stamp(db,result.operation_id,recorded_at)
    return result


def reverse(db, original):
    request=InventoryReversalRequest(original_operation_id=original.operation_id,
        idempotency_key=uuid4(),reason="Synthetic correction fixture")
    with Session(db["engine"]) as session:
        result=record_inventory_reversal(session,db["restaurant"],db["actor"],request)
    stamp(db,result.operation_id,datetime(2026,1,16,18,tzinfo=timezone.utc))
    return result


def request(http, params=None, url=None):
    db=http.db
    before,seq=snapshot(db),sequences(db["engine"])
    statements,transactions=[],[]
    def capture(c,cursor,sql,parameters,context,executemany):
        statements.append(sql)
        if sql.lstrip().startswith("SELECT restaurants."):
            with c.connection.cursor() as probe:
                probe.execute("SHOW transaction_isolation");isolation=probe.fetchone()[0]
                probe.execute("SHOW transaction_read_only");transactions.append((isolation,probe.fetchone()[0]))
    def forbidden(*args):raise AssertionError("Waste report must not flush or commit")
    event.listen(db["engine"],"before_cursor_execute",capture)
    event.listen(http.factory.class_,"before_flush",forbidden)
    event.listen(http.factory.class_,"before_commit",forbidden)
    try:
        response=http.client.get(url or path(http),params=PERIOD if params is None else params,headers={"Origin":ORIGIN})
    finally:
        event.remove(db["engine"],"before_cursor_execute",capture)
        event.remove(http.factory.class_,"before_flush",forbidden)
        event.remove(http.factory.class_,"before_commit",forbidden)
    assert all(s.lstrip().upper().startswith(("SELECT","SET TRANSACTION READ ONLY")) for s in statements)
    if transactions:assert transactions==[("repeatable read","on")]
    assert snapshot(db)==before and sequences(db["engine"])==seq
    assert db["engine"].pool.checkedout()==0
    assert response.headers["access-control-allow-origin"]==ORIGIN
    return response


def test_real_response_unknown_uninitialized_then_initialized_empty_period(http):
    response=request(http);assert response.status_code==200
    body=response.json()
    assert body["coverage"]=="ledger_unavailable" and body["gross_recorded_waste_quantity"] is None
    assert body["reconciliation"]["status"]=="uninitialized" and body["opening_recorded_at"] is None
    assert body["qualifying_waste_operation_count"]==body["reversed_qualifying_waste_count"]==0
    open_balance(http.db)
    body=request(http).json()
    assert body["coverage"]=="recorded_entries_only" and body["gross_recorded_waste_quantity"]=="0.0000"
    assert body["opening_recorded_at"].endswith("Z") and body["reconciliation"]["status"]=="reconciled"
    assert set(body)=={"restaurant_id","ingredient_id","name","unit","is_active","start_date","end_date","timezone","calculation_basis","coverage","gross_recorded_waste_quantity","qualifying_waste_operation_count","reversed_qualifying_waste_count","opening_recorded_at","reconciliation"}
    assert body["calculation_basis"]=="recorded_gross_waste_before_corrections"


def test_missing_saved_balance_is_unknown_not_zero(http):
    with http.db["engine"].begin() as c:c.execute(delete(Inventory).where(Inventory.ingredient_id==http.db["request"].ingredient_id))
    body=request(http).json()
    assert body["reconciliation"]["status"]=="unknown_stock" and body["gross_recorded_waste_quantity"] is None


def test_actual_waste_retries_and_later_reversal_keep_gross_exact(http):
    db=http.db;open_balance(db);key=uuid4()
    original=waste(db,key=key,recorded_at=None)
    repeated=waste(db,key=key,recorded_at=None)
    assert repeated==original
    stamp(db,original.operation_id)
    waste(db,"0.7501")
    before=request(http).json()
    assert before["gross_recorded_waste_quantity"]=="2.0001" and before["qualifying_waste_operation_count"]==2
    assert before["reversed_qualifying_waste_count"]==0
    reverse(db,original)
    corrected=request(http).json()
    assert corrected["gross_recorded_waste_quantity"]=="2.0001" and corrected["qualifying_waste_operation_count"]==2
    assert corrected["reversed_qualifying_waste_count"]==1 and corrected["reconciliation"]["status"]=="reconciled"
    following=request(http,params={"start_date":"2026-01-16","end_date":"2026-01-16"}).json()
    assert following["gross_recorded_waste_quantity"]=="0.0000" and following["reversed_qualifying_waste_count"]==0


def test_restaurant_local_midnight_uses_stored_timezone_and_inactive_history(http):
    db=http.db;open_balance(db);original=waste(db)
    stamp(db,original.operation_id,datetime(2026,1,16,7,59,59,tzinfo=timezone.utc))
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["request"].ingredient_id).values(is_active=False))
    body=request(http).json()
    assert body["timezone"]=="America/Los_Angeles" and body["is_active"] is False
    assert body["gross_recorded_waste_quantity"]=="1.2500"
    with db["engine"].begin() as c:c.execute(update(Restaurant).where(Restaurant.id==db["restaurant"]).values(timezone="UTC"))
    assert request(http).json()["gross_recorded_waste_quantity"]=="0.0000"


def test_cached_orm_timezone_cannot_override_snapshot(opening_db):
    db=opening_db;open_balance(db);original=waste(db)
    stamp(db,original.operation_id,datetime(2026,1,16,7,tzinfo=timezone.utc))
    with db["engine"].begin() as c:c.execute(update(Restaurant).where(Restaurant.id==db["restaurant"]).values(timezone="UTC"))
    with Session(db["engine"],expire_on_commit=False) as session:
        cached=session.get(Restaurant,db["restaurant"]);assert cached.timezone=="UTC"
        session.commit()
        with db["engine"].begin() as c:c.execute(update(Restaurant).where(Restaurant.id==db["restaurant"]).values(timezone="America/Los_Angeles"))
        result=service.get_inventory_waste_report(session,db["restaurant"],db["request"].ingredient_id,InventoryWasteReportQuery(**PERIOD))
        assert result.timezone=="America/Los_Angeles" and result.gross_recorded_waste_quantity==Decimal("1.25")
        assert not session.in_transaction()


@pytest.mark.parametrize("kind",["missing_restaurant","missing_ingredient","foreign_ingredient"])
def test_missing_and_foreign_scopes_are_same_safe_404(http,kind):
    restaurant_id=2147483647 if kind=="missing_restaurant" else None
    if kind=="foreign_ingredient":
        with http.db["engine"].begin() as c:
            restaurant_id=c.scalar(Restaurant.__table__.insert().values(
                name="Second synthetic restaurant",currency="USD",timezone="UTC",
            ).returning(Restaurant.id))
    response=request(http,url=path(http,restaurant_id=restaurant_id,
                                  ingredient_id=2147483647 if kind=="missing_ingredient" else None))
    assert response.status_code==404 and response.json()=={"detail":"Ingredient not found."}


@pytest.mark.parametrize("params",[{}, {"start_date":"bad","end_date":"bad"},
    {"start_date":"2026-01-16","end_date":"2026-01-15"},
    [*PERIOD.items(),("start_date","2026-01-15")],{**PERIOD,"timezone":"UTC"}])
def test_invalid_queries_issue_no_sql(http,params):
    calls=[]
    def capture(*args):calls.append(args[2])
    event.listen(http.db["engine"],"before_cursor_execute",capture)
    try:
        assert http.client.get(path(http),params=params).status_code==422 and calls==[]
    finally:event.remove(http.db["engine"],"before_cursor_execute",capture)


@pytest.mark.parametrize("kind",["invalid_timezone","outside_window_unit","outside_window_reason","nan_balance"])
def test_invalid_stored_data_outside_period_fails_whole_report(http,kind):
    db=http.db;opening=open_balance(db)
    with db["engine"].begin() as c:
        if kind=="invalid_timezone":c.execute(update(Restaurant).where(Restaurant.id==db["restaurant"]).values(timezone="private-invalid-zone"))
        elif kind=="outside_window_unit":c.execute(update(InventoryMovement).where(InventoryMovement.id==opening.movement_id).values(unit="kilograms"))
        elif kind=="outside_window_reason":c.execute(update(InventoryOperation).where(InventoryOperation.id==opening.operation_id).values(reason="\u001c"))
        else:c.execute(update(Inventory).where(Inventory.ingredient_id==db["request"].ingredient_id).values(quantity_on_hand=Decimal("NaN")))
    response=request(http)
    assert response.status_code==500 and response.json()=={"detail":"Unable to read recorded inventory waste."}


def test_current_discrepancy_does_not_hide_valid_recorded_waste(http):
    db=http.db;open_balance(db);waste(db)
    with db["engine"].begin() as c:c.execute(update(Inventory).where(Inventory.ingredient_id==db["request"].ingredient_id).values(quantity_on_hand=1))
    body=request(http).json()
    assert body["gross_recorded_waste_quantity"]=="1.2500" and body["reconciliation"]["status"]=="discrepancy"


@pytest.mark.parametrize("change",["waste","reversal"])
def test_concurrent_writer_keeps_report_snapshot_coherent(http,change):
    db=http.db;open_balance(db)
    original=waste(db) if change=="reversal" else None
    changed=False
    def commit_after_first_read(c,cursor,sql,params,context,executemany):
        nonlocal changed
        if not changed and sql.lstrip().startswith("SELECT restaurants."):
            changed=True
            if change=="waste":waste(db)
            else:reverse(db,original)
    event.listen(db["engine"],"after_cursor_execute",commit_after_first_read)
    try:old=http.client.get(path(http),params=PERIOD).json()
    finally:event.remove(db["engine"],"after_cursor_execute",commit_after_first_read)
    assert changed
    new=request(http).json()
    assert old["reconciliation"]["status"]==new["reconciliation"]["status"]=="reconciled"
    if change=="waste":
        assert old["gross_recorded_waste_quantity"]=="0.0000" and new["gross_recorded_waste_quantity"]=="1.2500"
    else:
        assert old["gross_recorded_waste_quantity"]==new["gross_recorded_waste_quantity"]=="1.2500"
        assert old["reversed_qualifying_waste_count"]==0 and new["reversed_qualifying_waste_count"]==1


def test_late_commit_of_synthetic_past_entry_changes_only_later_snapshot(http):
    db=http.db;open_balance(db)
    with db["engine"].connect() as c:
        transaction=c.begin()
        try:
            operation=c.scalar(InventoryOperation.__table__.insert().values(restaurant_id=db["restaurant"],
                kind="waste",idempotency_key=uuid4(),request_fingerprint="b"*64,
                recorded_by_user_id=db["actor"],reason="Synthetic delayed historical entry",created_at=STAMP).returning(InventoryOperation.id))
            c.execute(InventoryMovement.__table__.insert().values(restaurant_id=db["restaurant"],operation_id=operation,
                ingredient_id=db["request"].ingredient_id,quantity_delta=Decimal("-1"),unit="grams",is_opening=False))
            c.execute(update(Inventory).where(Inventory.ingredient_id==db["request"].ingredient_id).values(quantity_on_hand=Inventory.quantity_on_hand-1))
            old=http.client.get(path(http),params=PERIOD).json()
            assert old["gross_recorded_waste_quantity"]=="0.0000"
            transaction.commit()
        finally:
            if transaction.is_active:transaction.rollback()
    new=request(http).json()
    assert new["gross_recorded_waste_quantity"]=="1.0000" and new["reconciliation"]["status"]=="reconciled"


def test_database_readonly_blocks_accidental_write_and_next_request_recovers(http,monkeypatch):
    original=service.load_inventory_reconciliation
    def attempt(session,ingredient_id):session.execute(update(Inventory).where(Inventory.ingredient_id==ingredient_id).values(quantity_on_hand=0))
    before=snapshot(http.db);seq=sequences(http.db["engine"])
    monkeypatch.setattr(service,"load_inventory_reconciliation",attempt)
    response=http.client.get(path(http),params=PERIOD)
    assert response.status_code==500 and snapshot(http.db)==before and sequences(http.db["engine"])==seq
    monkeypatch.setattr(service,"load_inventory_reconciliation",original)
    assert request(http).status_code==200


def test_owned_failure_rolls_back_and_caller_pending_work_is_preserved(opening_db,monkeypatch):
    db=opening_db;original=service.load_inventory_reconciliation
    with Session(db["engine"]) as session:
        def fail(session,ingredient_id):session.execute(text("SELECT 1/0"))
        monkeypatch.setattr(service,"load_inventory_reconciliation",fail)
        with pytest.raises(DBAPIError):service.get_inventory_waste_report(session,db["restaurant"],db["request"].ingredient_id,InventoryWasteReportQuery(**PERIOD))
        assert not session.in_transaction()
        monkeypatch.setattr(service,"load_inventory_reconciliation",original)
        assert service.get_inventory_waste_report(session,db["restaurant"],db["request"].ingredient_id,InventoryWasteReportQuery(**PERIOD)).coverage=="ledger_unavailable"
        ingredient=session.get(Ingredient,db["request"].ingredient_id)
        ingredient.name="Caller pending name"
        transaction=session.get_transaction()
        with pytest.raises(service.InventoryWasteReportError,match="fresh_session_required"):
            service.get_inventory_waste_report(session,db["restaurant"],ingredient.id,InventoryWasteReportQuery(**PERIOD))
        assert session.get_transaction() is transaction and ingredient in session.dirty
