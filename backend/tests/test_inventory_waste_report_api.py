"""HTTP waste-report contract; real PostgreSQL reads are tested separately."""
from datetime import date, datetime, timezone
from decimal import Decimal, Inexact
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.api import inventory as inventory_api
from app.api import inventory_waste_report as api
from app.api.dependencies import get_db
from app.core.config import CorsSettings
from app.main import create_legacy_development_app
from app.schemas.inventory_waste_report import InventoryWasteReportRead
from app.services.inventory_waste_report import InventoryWasteReportError
from app.services.inventory_movement_history import InventoryMovementHistoryError
from app.services.inventory_reconciliation import InventoryReconciliationError

PATH = "/api/v1/restaurants/1/ingredients/2/inventory/waste"
ORIGIN = "http://127.0.0.1:5173"
PERIOD = {"start_date": "2026-01-15", "end_date": "2026-01-15"}


def report(restaurant_id=1, ingredient_id=2, period=None):
    return InventoryWasteReportRead(
        restaurant_id=restaurant_id, ingredient_id=ingredient_id, name="Synthetic Rice",
        unit="grams", is_active=True, timezone="America/Los_Angeles",
        start_date=period.start_date, end_date=period.end_date,
        calculation_basis="recorded_gross_waste_before_corrections",
        gross_recorded_waste_quantity=None, qualifying_waste_operation_count=0,
        reversed_qualifying_waste_count=0, coverage="ledger_unavailable", opening_recorded_at=None,
        reconciliation={"status": "uninitialized", "quantity_on_hand": Decimal("2"),
            "stock_updated_at": datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
            "ledger_quantity": None, "difference": None, "movement_count": 0,
            "opening_operation_id": None},
    )


@pytest.fixture
def http(monkeypatch):
    state = SimpleNamespace(calls=[], events=[], failure=None, session=object())
    app = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    def database():
        state.events.append("open")
        try: yield state.session
        finally: state.events.append("close")
    def read(session, restaurant_id, ingredient_id, period):
        assert session is state.session
        state.calls.append((restaurant_id, ingredient_id, period.start_date, period.end_date))
        if state.failure is not None: raise state.failure
        return report(restaurant_id, ingredient_id, period)
    app.dependency_overrides[get_db] = database
    monkeypatch.setattr(api, "get_inventory_waste_report", read)
    with TestClient(app) as client: yield client, state


def test_exact_response_shape_dates_null_coverage_and_saved_facts(http):
    client, state = http
    response = client.get(PATH, params=PERIOD, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "ingredient_id": 2, "name": "Synthetic Rice", "unit": "grams",
        "is_active": True, "timezone": "America/Los_Angeles", **PERIOD,
        "calculation_basis": "recorded_gross_waste_before_corrections",
        "gross_recorded_waste_quantity": None, "qualifying_waste_operation_count": 0,
        "reversed_qualifying_waste_count": 0, "coverage": "ledger_unavailable", "opening_recorded_at": None,
        "reconciliation": {"status": "uninitialized", "quantity_on_hand": "2.0000",
            "stock_updated_at": "2026-01-15T18:00:00Z", "ledger_quantity": None,
            "difference": None, "movement_count": 0, "opening_operation_id": None},
    }
    assert state.calls == [(1, 2, date(2026, 1, 15), date(2026, 1, 15))]
    assert state.events == ["open", "close"]
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize("params", [
    {}, {"start_date": "2026-01-15"}, {"end_date": "2026-01-15"},
    {"start_date": "2026-02-30", "end_date": "2026-03-01"},
    {"start_date": "2026-01-16", "end_date": "2026-01-15"},
    {"start_date": "2025-01-01", "end_date": "2026-01-02"},
    {"start_date": "2026-01-15T00:00:00Z", "end_date": "2026-01-15"},
    {"start_date": "1", "end_date": "2"},
    {"start_date": "2026-1-15", "end_date": "2026-01-15"},
    {"start_date": "", "end_date": "2026-01-15"},
])
def test_missing_malformed_reversed_and_oversized_dates_never_call_service(http, params):
    client, state = http
    assert client.get(PATH, params=params).status_code == 422
    assert not state.calls


@pytest.mark.parametrize("field", ["restaurant_id", "ingredient_id"])
@pytest.mark.parametrize("value", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_path_ids_never_call_service(http, field, value):
    client, state = http
    path = PATH.replace("/1/", f"/{value}/") if field == "restaurant_id" else PATH.replace("/2/", f"/{value}/")
    assert client.get(path, params=PERIOD).status_code == 422 and not state.calls


@pytest.mark.parametrize("extra", [
    [("timezone", "UTC")], [("limit", "50")], [("role", "owner")], [("unit", "kg")],
    [("start_date", "2026-01-15")], [("end_date", "2026-01-16")], [("", "")],
])
def test_unknown_and_duplicate_query_rejected_before_session(http, extra):
    client, state = http
    response = client.get(PATH, params=list(PERIOD.items()) + extra)
    assert response.status_code == 422 and not state.calls and not state.events
    assert all(e["loc"][0] == "query" for e in response.json()["detail"])


def test_future_and_maximum_366_day_ranges_preserve_supplied_dates(http):
    client, state = http
    for params in [{"start_date":"2099-01-01", "end_date":"2099-01-01"},
                   {"start_date":"2024-01-01", "end_date":"2024-12-31"}]:
        response = client.get(PATH, params=params)
        assert response.status_code == 200
        assert all(response.json()[k] == v for k, v in params.items())


@pytest.mark.parametrize("content", ['{"start_date":"2099-01-01","restaurant_id":9}', '{"broken":'])
def test_get_body_cannot_override_dates_or_scope(http, content):
    client, state = http
    response = client.request("GET", PATH, params=PERIOD, content=content, headers={"Content-Type":"application/json"})
    assert response.status_code == 200 and response.json()["start_date"] == PERIOD["start_date"]
    assert state.calls[0][:2] == (1, 2)


@pytest.mark.parametrize("exception", [InventoryWasteReportError, InventoryReconciliationError, InventoryMovementHistoryError])
def test_only_missing_scope_becomes_generic_404(http, exception):
    client, state = http
    state.failure = exception("ingredient_not_found")
    response = client.get(PATH, params=PERIOD)
    assert response.status_code == 404 and response.json() == {"detail":"Ingredient not found."}


@pytest.mark.parametrize("exception", [
    InventoryWasteReportError("private-invalid-timezone"), InventoryReconciliationError("private-invalid-history"),
    InventoryMovementHistoryError("private-invalid-metadata"),
    OperationalError("private-SQL", {}, Exception("private-credentials")),
    Inexact("private-arithmetic"), OverflowError("private-overflow"),
    ValidationError.from_exception_data("private-model", []),
])
def test_sanitized_failure_cors_and_next_request_recovery(http, caplog, exception):
    client, state = http
    state.failure = exception
    response = client.get(PATH, params=PERIOD, headers={"Origin":ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail":"Unable to read recorded inventory waste."}
    assert "private-" not in response.text + caplog.text
    assert type(exception).__name__ in caplog.text and all(not record.exc_info for record in caplog.records)
    assert response.headers["access-control-allow-origin"] == ORIGIN
    state.failure = None
    assert client.get(PATH, params=PERIOD).status_code == 200
    assert state.events == ["open","close"] * 2


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_stock_writes_not_exposed(http, method):
    client, state = http
    assert client.request(method, PATH, params=PERIOD).status_code == 405
    assert not state.events and not state.calls


def test_openapi_cors_and_existing_inventory_route(http, monkeypatch):
    client, state = http
    assert client.options(PATH, headers={"Origin":ORIGIN,"Access-Control-Request-Method":"GET"}).status_code == 200
    document = client.get("/openapi.json").json()
    route = document["paths"]["/api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/waste"]
    assert set(route) == {"get"} and "requestBody" not in route["get"]
    assert {"200","404","422","500"} <= set(route["get"]["responses"])
    assert {(p["in"],p["name"]) for p in route["get"]["parameters"]} == {
        ("path","restaurant_id"),("path","ingredient_id"),("query","start_date"),("query","end_date"),
    }
    assert all(p["required"] for p in route["get"]["parameters"])
    assert not state.calls and not state.events
    monkeypatch.setattr(inventory_api,"list_restaurant_inventory",lambda session, restaurant_id: [])
    assert client.get("/api/v1/restaurants/1/inventory").json() == [] and not state.calls
