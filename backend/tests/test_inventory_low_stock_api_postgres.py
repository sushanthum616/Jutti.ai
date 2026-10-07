"""Real low-stock HTTP reads against a guarded, migrated owned scratch database.

Reuse the proven low-stock reader fixture's target/peer/revision/empty-state guards
and synthetic records. Requests use the real get_db, repository and calculator.
No development data, migrations, production thresholds or auth state are changed.
"""
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, insert, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import CorsSettings
from app.main import create_app
from app.models import Ingredient, Inventory
from test_inventory_low_stock_postgres import SAVED_AT, db, snapshot

ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def http(db, monkeypatch):
    from app.core import database

    session_events = []

    class RequestSession(Session):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            session_events.append(("open", self))

        def close(self):
            try:
                return super().close()
            finally:
                session_events.append(("close", self))

    factory = sessionmaker(bind=db.engine, class_=RequestSession, autoflush=True)
    monkeypatch.setattr(database, "SessionLocal", factory)
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    with TestClient(app) as client:
        yield SimpleNamespace(db=db, factory=factory, client=client, session_events=session_events)


def path(http, restaurant_id=None):
    identifier = http.db.restaurant_id if restaurant_id is None else restaurant_id
    return f"/api/v1/restaurants/{identifier}/inventory/low-stock"


def request(http, *, restaurant_id=None, params=None, body=None, expected_queries=1, url=None):
    """Capture only the endpoint; setup and snapshots are outside instrumentation."""
    engine = http.db.engine
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def forbidden(*args):
        raise AssertionError("Low-stock HTTP read must not flush or commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(http.factory.class_, "before_flush", forbidden)
    event.listen(http.factory.class_, "before_commit", forbidden)
    try:
        options = dict(params=params, headers={"Origin": ORIGIN})
        if body is not None:
            options["json"] = body
        response = http.client.request("GET", url or path(http, restaurant_id), **options)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(http.factory.class_, "before_flush", forbidden)
        event.remove(http.factory.class_, "before_commit", forbidden)
    assert len(statements) == expected_queries
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in statements)
    assert engine.pool.checkedout() == 0
    assert snapshot(engine) == before
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers
    return response


def test_http_exact_statuses_decimal_strings_nulls_timestamps_and_repeatability(http):
    response = request(http)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"restaurant_id", "calculation_basis", "ingredients"}
    assert body["restaurant_id"] == http.db.restaurant_id
    assert body["calculation_basis"] == "saved_stock_and_configured_thresholds"
    assert [row["ingredient_id"] for row in body["ingredients"]] == sorted(http.db.ids.values())
    expected = {
        "below": (True, "9.0000", "10.0000", "low_stock"),
        "boundary": (True, "10.0000", "10.0000", "low_stock"),
        "above": (True, "10.0001", "10.0000", "above_threshold"),
        "unknown_configured": (True, None, "10.0000", "unknown_stock"),
        "unconfigured": (True, "0.0000", None, "unconfigured"),
        "unknown_unconfigured": (True, None, None, "unknown_stock"),
        "inactive": (False, "5.0000", "0.0000", "inactive"),
        "zero": (True, "0.0000", "0.0000", "low_stock"),
        "inactive_missing": (False, None, None, "inactive"),
    }
    for row in body["ingredients"]:
        active, stock, threshold, status = expected[row["name"]]
        assert row == {
            "ingredient_id": http.db.ids[row["name"]], "name": row["name"],
            "unit": "grams", "is_active": active, "quantity_on_hand": stock,
            "stock_updated_at": "2026-01-15T18:00:00Z" if stock is not None else None,
            "threshold_quantity": threshold, "threshold_unit": "grams" if threshold is not None else None,
            "status": status,
        }
    assert request(http).json() == body
    opened = [session for action, session in http.session_events if action == "open"]
    closed = [session for action, session in http.session_events if action == "close"]
    assert len(opened) == len(closed) == 2 and opened == closed and opened[0] is not opened[1]


def test_missing_empty_and_other_restaurant_are_distinct(http):
    missing = request(http, restaurant_id=2147483647)
    assert missing.status_code == 404 and missing.json() == {"detail": "Restaurant not found."}
    empty = request(http, restaurant_id=http.db.empty_id)
    assert empty.status_code == 200 and empty.json() == {
        "restaurant_id": http.db.empty_id, "calculation_basis": "saved_stock_and_configured_thresholds", "ingredients": [],
    }
    other = request(http, restaurant_id=http.db.other_id)
    assert other.status_code == 200
    assert [row["ingredient_id"] for row in other.json()["ingredients"]] == [http.db.foreign_ingredient]
    assert other.json()["ingredients"][0]["status"] == "above_threshold"


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_ids_execute_no_sql(http, identifier):
    response = request(http, restaurant_id=identifier, expected_queries=0)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]


@pytest.mark.parametrize("params", [
    {"restaurant_id": "2"}, {"ingredient_id": "1"}, {"start_date": "2026-01-15"},
    {"quantity_on_hand": "0"}, {"threshold_quantity": "0"}, {"status": "low_stock"},
    [("unit", "grams"), ("unit", "grams")], [("unit", "grams"), ("unit", "kg")],
])
def test_unsupported_and_repeated_queries_reject_before_sql(http, params):
    response = request(http, params=params, expected_queries=0)
    assert response.status_code == 422
    assert all(error["loc"][0] == "query" for error in response.json()["detail"])
    assert not http.session_events


def test_get_body_never_overrides_stock_policy_or_scope(http):
    normal = request(http).json()
    response = request(http, body={"restaurant_id": http.db.other_id,
        "quantity_on_hand": "0.0000", "threshold_quantity": "99999999.9999", "role": "owner"})
    assert response.status_code == 200 and response.json() == normal


@pytest.mark.parametrize("direction", ["foreign_child", "foreign_parent", "empty_parent"])
def test_foreign_balances_fail_whole_response_without_omission(http, direction, caplog):
    db = http.db
    restaurant_id, ingredient_id = (
        (db.other_id, db.ids["unknown_unconfigured"]) if direction == "foreign_child" else
        (db.restaurant_id if direction == "foreign_parent" else db.empty_id, db.foreign_ingredient)
    )
    with db.engine.begin() as c:
        c.execute(insert(Inventory).values(restaurant_id=restaurant_id, ingredient_id=ingredient_id,
            quantity_on_hand=Decimal("3"), updated_at=SAVED_AT))
    response = request(http, restaurant_id=db.empty_id if direction == "empty_parent" else db.restaurant_id)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to assess inventory low stock."}
    assert "InventoryLowStockConsistencyError" in caplog.text
    assert "ingredients" not in response.json()


@pytest.mark.parametrize("name", ["below", "inactive", "unknown_configured"])
def test_unit_mismatch_remains_error_even_inactive_or_without_stock(http, name):
    with http.db.engine.begin() as c:
        c.execute(update(Ingredient).where(Ingredient.id == http.db.ids[name]).values(unit="kilograms"))
    response = request(http)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to assess inventory low stock."}


def test_nan_saved_stock_returns_sanitized_failure(http):
    with http.db.engine.begin() as c:
        c.execute(update(Inventory).where(Inventory.id == http.db.balances["below"]).values(quantity_on_hand=Decimal("NaN")))
    response = request(http)
    assert response.status_code == 500 and response.json() == {"detail": "Unable to assess inventory low stock."}


def test_actual_database_error_cleans_session_and_next_request_recovers(http, caplog):
    fail_once = True

    def broken_statement(connection, cursor, statement, parameters, context, executemany):
        nonlocal fail_once
        if fail_once and "low_stock_facts" in statement:
            fail_once = False
            return "SELECT 1 / 0 /* private-error-marker */", ()
        return statement, parameters

    event.listen(http.db.engine, "before_cursor_execute", broken_statement, retval=True)
    try:
        failed = request(http)
        assert not fail_once and failed.status_code == 500
        assert failed.json() == {"detail": "Unable to assess inventory low stock."}
        assert "DataError" in caplog.text
        assert "private-error-marker" not in failed.text + caplog.text
        assert request(http).status_code == 200
    finally:
        event.remove(http.db.engine, "before_cursor_execute", broken_statement)
    opened = [session for action, session in http.session_events if action == "open"]
    closed = [session for action, session in http.session_events if action == "close"]
    assert len(opened) == len(closed) == 2 and opened == closed and opened[0] is not opened[1]


def test_existing_saved_inventory_route_keeps_its_original_shape(http):
    response = request(http, url=f"/api/v1/restaurants/{http.db.restaurant_id}/inventory", expected_queries=2)
    assert response.status_code == 200 and len(response.json()) == len(http.db.balances)
    for row in response.json():
        assert set(row) == {"id", "restaurant_id", "ingredient_id", "quantity_on_hand", "updated_at"}
        assert row["restaurant_id"] == http.db.restaurant_id
        assert row["updated_at"] == "2026-01-15T18:00:00Z"
