"""History reads against an owned, migrated local scratch PostgreSQL database."""
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, insert, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.core.config import CorsSettings
from app.main import create_app
from app.models import Ingredient, Inventory, InventoryMovement, InventoryOperation, UserIdentityLink
from app.services import inventory_movement_history as service
from test_current_user_api_postgres import SyntheticRuntime, signed_access, signing_keys
from test_current_user_postgres import ISSUER
from test_inventory_reconciliation_postgres import opening_db, open_balance, receipt, snapshot

ORIGIN = "http://127.0.0.1:5173"


def sequences(engine):
    with engine.connect() as c:
        names = c.execute(text("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")).scalars().all()
        quote = c.dialect.identifier_preparer.quote
        return {name: tuple(c.execute(text(f'SELECT last_value,is_called FROM public.{quote(name)}')).one()) for name in names}


def history_auth(db, signing_key):
    identity = VerifiedCognitoIdentity(ISSUER, "synthetic-history-manager")
    with db["engine"].begin() as connection:
        connection.execute(insert(UserIdentityLink).values(
            user_id=db["actor"], issuer=identity.issuer, subject=identity.subject, state="active"))
    return (SyntheticRuntime(ISSUER, signing_key, []),
            {"Authorization": "Bearer " + signed_access(signing_key, identity)})


@pytest.fixture
def http(opening_db, monkeypatch, signing_keys):
    from app.core import database
    db = opening_db
    factory = sessionmaker(bind=db["engine"])
    monkeypatch.setattr(database, "SessionLocal", factory)
    runtime, headers = history_auth(db, signing_keys[0])
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN],
                                  cors_movement_history_enabled=True),
                     auth_runtime=runtime, auth_session_factory=factory)
    with TestClient(app, headers=headers) as client:
        yield SimpleNamespace(db=db, factory=factory, client=client)


def path(http, restaurant_id=None, ingredient_id=None):
    db = http.db
    return f'/api/v1/restaurants/{restaurant_id or db["restaurant"]}/ingredients/{ingredient_id or db["request"].ingredient_id}/inventory/history'


def read(db, **kwargs):
    with Session(db["engine"]) as session:
        return service.get_inventory_movement_history(session, db["restaurant"], db["request"].ingredient_id, **kwargs)


def request(http, **kwargs):
    db = http.db
    before, seq = snapshot(db), sequences(db["engine"])
    statements, transactions = [], []

    def capture(c, cursor, sql, params, context, executemany):
        statements.append(sql)
        if sql.lstrip().startswith("SELECT ingredients."):
            with c.connection.cursor() as probe:
                probe.execute("SHOW transaction_isolation")
                isolation = probe.fetchone()[0]
                probe.execute("SHOW transaction_read_only")
                transactions.append((isolation, probe.fetchone()[0]))

    def forbidden(*args):
        raise AssertionError("History reads must not flush or commit")

    event.listen(db["engine"], "before_cursor_execute", capture)
    event.listen(http.factory.class_, "before_flush", forbidden)
    event.listen(http.factory.class_, "before_commit", forbidden)
    try:
        response = http.client.get(kwargs.pop("url", path(http)), headers={"Origin": ORIGIN}, **kwargs)
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
        event.remove(http.factory.class_, "before_flush", forbidden)
        event.remove(http.factory.class_, "before_commit", forbidden)
    assert all(sql.lstrip().upper().startswith(("SELECT", "SET TRANSACTION READ ONLY")) for sql in statements)
    if transactions:
        assert transactions == [("repeatable read", "on")]
    assert snapshot(db) == before and sequences(db["engine"]) == seq
    assert db["engine"].pool.checkedout() == 0
    assert response.headers["access-control-allow-origin"] == ORIGIN
    return response


def test_real_http_unknown_uninitialized_and_inactive_saved_balances(http):
    result = request(http)
    assert result.status_code == 200
    body = result.json()
    assert body["reconciliation"]["status"] == "uninitialized" and body["movements"] == []
    assert body["reconciliation"]["quantity_on_hand"] == "5000.0000"
    assert body["reconciliation"]["ledger_quantity"] is None
    assert body["reconciliation"]["movement_count"] == 0
    with http.db["engine"].begin() as c:
        c.execute(update(Ingredient).where(Ingredient.id == http.db["request"].ingredient_id).values(is_active=False))
    assert request(http).json()["is_active"] is False
    with http.db["engine"].begin() as c:
        c.execute(delete(Inventory).where(Inventory.ingredient_id == http.db["request"].ingredient_id))
    unknown = request(http).json()
    assert unknown["reconciliation"]["status"] == "unknown_stock"
    assert unknown["reconciliation"]["quantity_on_hand"] is None
    assert unknown["reconciliation"]["stock_updated_at"] is None


def test_real_http_pages_and_full_summary_and_exhaustion(http):
    opening = open_balance(http.db)
    receipt(http.db, Decimal("2.1250"))
    receipt(http.db, Decimal("1.0001"))
    first = request(http, params={"limit": 1}).json()
    assert first["reconciliation"]["status"] == "reconciled"
    assert first["reconciliation"]["ledger_quantity"] == "5003.1251"
    assert first["reconciliation"]["difference"] == "0.0000"
    assert first["reconciliation"]["movement_count"] == 3
    assert first["reconciliation"]["opening_operation_id"] == opening.operation_id
    row = first["movements"][0]
    assert row["kind"] == "receipt" and row["quantity_delta"] == "1.0001"
    assert row["operation_recorded_at"].endswith("Z") and row["reason"] == "Synthetic receipt"
    assert set(row) == {"movement_id", "operation_id", "kind", "quantity_delta", "unit", "is_opening", "operation_recorded_at", "reason", "order_id", "reverses_operation_id"}
    assert first["next_before_movement_id"] == row["movement_id"]
    second = request(http, params={"limit": 1, "before_movement_id": row["movement_id"]}).json()
    assert second["reconciliation"] == first["reconciliation"]
    assert second["movements"][0]["quantity_delta"] == "2.1250"
    last = request(http, params={"limit": 1, "before_movement_id": second["next_before_movement_id"]}).json()
    assert last["movements"][0]["movement_id"] == opening.movement_id and last["next_before_movement_id"] is None
    exhausted = request(http, params={"before_movement_id": opening.movement_id}).json()
    assert exhausted["movements"] == [] and exhausted["next_before_movement_id"] is None
    assert exhausted["reconciliation"] == first["reconciliation"]



def test_browser_page_size_with_synthetic_rice_ledger(http):
    opening = open_balance(http.db)
    for _ in range(50):
        receipt(http.db, Decimal("2.1250"))

    preflight = http.client.options(path(http), headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "Authorization",
    })
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    assert "authorization" in preflight.headers["access-control-allow-headers"].lower()

    first_response = request(http, params={"limit": 50})
    assert first_response.status_code == 200
    first = first_response.json()
    assert first["name"] == "Rice" and first["unit"] == "grams"
    assert first["limit"] == 50 and len(first["movements"]) == 50
    ids = [row["movement_id"] for row in first["movements"]]
    assert ids == sorted(set(ids), reverse=True)
    assert all(row["kind"] == "receipt" and row["quantity_delta"] == "2.1250"
               for row in first["movements"])
    cursor = first["next_before_movement_id"]
    assert cursor == ids[-1] and opening.movement_id < cursor
    summary = first["reconciliation"]
    assert summary["status"] == "reconciled" and summary["movement_count"] == 51
    assert summary["quantity_on_hand"] == summary["ledger_quantity"] == "5106.2500"
    assert summary["difference"] == "0.0000"

    second_response = request(http, params={"limit": 50, "before_movement_id": cursor})
    assert second_response.status_code == 200
    second = second_response.json()
    assert second["limit"] == 50 and second["reconciliation"] == summary
    assert len(second["movements"]) == 1 and second["next_before_movement_id"] is None
    row = second["movements"][0]
    assert (row["movement_id"], row["kind"], row["quantity_delta"]) == (
        opening.movement_id, "opening", "5000.0000",
    )

    signed_out = http.client.build_request("GET", path(http), params={"limit": 50},
                                           headers={"Origin": ORIGIN})
    del signed_out.headers["Authorization"]
    denied = http.client.send(signed_out)
    assert denied.status_code == 401 and denied.headers["www-authenticate"] == "Bearer"


def test_discrepancy_is_200_without_repair(http):
    open_balance(http.db)
    with http.db["engine"].begin() as c:
        c.execute(update(Inventory).where(Inventory.ingredient_id == http.db["request"].ingredient_id).values(quantity_on_hand=Decimal("1")))
    body = request(http).json()
    assert body["reconciliation"]["status"] == "discrepancy"
    assert body["reconciliation"]["difference"] == "-4999.0000"


@pytest.mark.parametrize("which", ["restaurant", "ingredient", "both"])
def test_scoped_missing_is_generic_404(http, which):
    response = request(http, url=path(http, restaurant_id=2147483647 if which in {"restaurant", "both"} else None,
                                    ingredient_id=2147483647 if which in {"ingredient", "both"} else None))
    if which == "ingredient":
        assert response.status_code == 404 and response.json() == {"detail": "Ingredient not found."}
    else:
        assert response.status_code == 403 and response.json() == {"detail": "Access denied."}


@pytest.mark.parametrize("params", [{"limit":0}, {"before_movement_id":0}, {"start_date":"x"}, [("limit",1),("limit",1)]])
def test_bad_query_performs_only_context_sql(http, params):
    calls = []
    def capture(*args):
        calls.append(args[2])
    event.listen(http.db["engine"], "before_cursor_execute", capture)
    try:
        response = http.client.get(path(http), params=params)
        assert response.status_code == 422 and len(calls) == 1 and "user_identity_links" in calls[0]
    finally:
        event.remove(http.db["engine"], "before_cursor_execute", capture)


def test_off_page_corruption_fails_entire_response(http):
    opening = open_balance(http.db)
    receipt(http.db)
    with http.db["engine"].begin() as c:
        c.execute(update(InventoryMovement).where(InventoryMovement.id == opening.movement_id).values(unit="kilograms"))
    response = request(http, params={"limit": 1})
    assert response.status_code == 500 and response.json() == {"detail": "Unable to read inventory movement history."}


def test_concurrent_receipt_never_mixes_summary_and_history(http):
    open_balance(http.db)
    changed = False

    def change(c, cursor, sql, params, context, executemany):
        nonlocal changed
        if not changed and sql.lstrip().startswith("SELECT ingredients."):
            changed = True
            receipt(http.db, Decimal("2"))

    event.listen(http.db["engine"], "after_cursor_execute", change)
    try:
        response = http.client.get(path(http))
    finally:
        event.remove(http.db["engine"], "after_cursor_execute", change)
    assert changed and response.status_code == 200
    old = response.json()
    assert old["reconciliation"]["quantity_on_hand"] == "5000.0000"
    assert old["reconciliation"]["ledger_quantity"] == "5000.0000" and len(old["movements"]) == 1
    new = request(http).json()
    assert new["reconciliation"]["quantity_on_hand"] == "5002.0000"
    assert new["reconciliation"]["ledger_quantity"] == "5002.0000" and len(new["movements"]) == 2


def test_failure_rolls_back_and_same_session_can_retry(opening_db, monkeypatch):
    db = opening_db
    original = service.load_inventory_reconciliation
    with Session(db["engine"]) as session:
        def fail(session, ingredient_id):
            session.execute(text("SELECT 1 / 0"))
        monkeypatch.setattr(service, "load_inventory_reconciliation", fail)
        with pytest.raises(Exception) as caught:
            service.get_inventory_movement_history(session, db["restaurant"], db["request"].ingredient_id)
        from sqlalchemy.exc import DBAPIError
        assert isinstance(caught.value, DBAPIError) and not session.in_transaction()
        monkeypatch.setattr(service, "load_inventory_reconciliation", original)
        assert service.get_inventory_movement_history(session, db["restaurant"], db["request"].ingredient_id).reconciliation.status == "uninitialized"
        assert not session.in_transaction()


def test_postgres_read_only_blocks_accidental_write(http, monkeypatch):
    def attempted_write(session, ingredient_id):
        session.execute(update(Inventory).where(Inventory.ingredient_id == ingredient_id).values(quantity_on_hand=0))
    monkeypatch.setattr(service, "load_inventory_reconciliation", attempted_write)
    before, seq = snapshot(http.db), sequences(http.db["engine"])
    response = http.client.get(path(http))
    assert response.status_code == 500 and snapshot(http.db) == before
    assert sequences(http.db["engine"]) == seq and http.db["engine"].pool.checkedout() == 0


def test_nonfresh_session_rejection_preserves_pending_caller_work(opening_db):
    db = opening_db
    with Session(db["engine"]) as session:
        ingredient = session.get(Ingredient, db["request"].ingredient_id)
        ingredient.name = "Uncommitted caller name"
        pending = Ingredient(restaurant_id=db["restaurant"], name="Pending", unit="grams", unit_cost=Decimal("1"), is_active=True)
        session.add(pending)
        transaction = session.get_transaction()
        with pytest.raises(service.InventoryMovementHistoryError, match="fresh_session_required"):
            service.get_inventory_movement_history(session, db["restaurant"], ingredient.id)
        assert session.get_transaction() is transaction and pending in session.new and ingredient in session.dirty
        assert pending.id is None and ingredient.name == "Uncommitted caller name"
