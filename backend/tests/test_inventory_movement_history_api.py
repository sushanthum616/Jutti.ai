"""HTTP contract boundaries; database snapshot behavior is tested separately."""
from datetime import datetime, timezone
from decimal import Decimal, Inexact
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.api import inventory as inventory_api
from app.api import inventory_movement_history as api
from app.api.dependencies import get_db
from app.core.config import CorsSettings
from app.main import create_app
from app.schemas.inventory_movement_history import InventoryMovementHistoryRead
from app.services.inventory_movement_history import InventoryMovementHistoryError
from app.services.inventory_reconciliation import InventoryReconciliationError

PATH = "/api/v1/restaurants/1/ingredients/2/inventory/history"
ORIGIN = "http://127.0.0.1:5173"


def report(restaurant_id=1, ingredient_id=2, limit=50):
    return InventoryMovementHistoryRead(
        restaurant_id=restaurant_id, ingredient_id=ingredient_id, name="Synthetic Rice",
        unit="grams", is_active=True, limit=limit, movements=(), next_before_movement_id=None,
        reconciliation={"status": "uninitialized", "quantity_on_hand": Decimal("2"),
            "stock_updated_at": datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
            "ledger_quantity": None, "difference": None, "movement_count": 0,
            "opening_operation_id": None},
    )


@pytest.fixture
def http(monkeypatch):
    state = SimpleNamespace(calls=[], events=[], failure=None, session=object())
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))

    def database():
        state.events.append("open")
        try:
            yield state.session
        finally:
            state.events.append("close")

    def read(session, restaurant_id, ingredient_id, *, limit=50, before_movement_id=None):
        assert session is state.session
        state.calls.append((restaurant_id, ingredient_id, limit, before_movement_id))
        if state.failure is not None:
            raise state.failure
        return report(restaurant_id, ingredient_id, limit)

    app.dependency_overrides[get_db] = database
    monkeypatch.setattr(api, "get_inventory_movement_history", read)
    with TestClient(app) as client:
        yield client, state


def test_exact_wire_shape_defaults_and_no_private_operation_fields(http):
    client, state = http
    response = client.get(PATH, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "ingredient_id": 2, "name": "Synthetic Rice", "unit": "grams",
        "is_active": True, "limit": 50, "next_before_movement_id": None, "movements": [],
        "reconciliation": {"status": "uninitialized", "quantity_on_hand": "2.0000",
            "stock_updated_at": "2026-01-15T18:00:00Z", "ledger_quantity": None,
            "difference": None, "movement_count": 0, "opening_operation_id": None},
    }
    assert state.calls == [(1, 2, 50, None)] and state.events == ["open", "close"]
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_valid_page_parameters_and_maximum_path_ids(http):
    client, state = http
    path = PATH.replace("/1/", "/2147483647/").replace("/2/", "/2147483647/")
    response = client.get(path, params={"limit": "100", "before_movement_id": "2147483647"})
    assert response.status_code == 200
    assert state.calls == [(2147483647, 2147483647, 100, 2147483647)]


@pytest.mark.parametrize("field", ["restaurant_id", "ingredient_id"])
@pytest.mark.parametrize("value", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_path_never_invokes_service(http, field, value):
    client, state = http
    path = PATH.replace("/1/", f"/{value}/") if field == "restaurant_id" else PATH.replace("/2/", f"/{value}/")
    response = client.get(path)
    assert response.status_code == 422 and not state.calls
    assert any(error["loc"] == ["path", field] for error in response.json()["detail"])


@pytest.mark.parametrize("params", [
    {"limit": "0"}, {"limit": "101"}, {"limit": "abc"}, {"limit": "1.5"},
    {"before_movement_id": "0"}, {"before_movement_id": "-1"},
    {"before_movement_id": "2147483648"}, {"before_movement_id": "abc"},
    {"before_movement_id": "1.5"}, {"before_movement_id": ""},
])
def test_invalid_page_values_never_invoke_service(http, params):
    client, state = http
    assert client.get(PATH, params=params).status_code == 422 and not state.calls


@pytest.mark.parametrize("params", [
    {"restaurant_id": "3"}, {"actor_id": "1"}, {"status": "reconciled"},
    {"start_date": "2026-01-15"}, [("limit", "1"), ("limit", "1")],
    [("before_movement_id", "2"), ("before_movement_id", "3")], [("", "")],
])
def test_unsupported_or_duplicate_queries_reject_before_session(http, params):
    client, state = http
    response = client.get(PATH, params=params)
    assert response.status_code == 422 and not state.calls and not state.events
    assert all(e["loc"][0] == "query" for e in response.json()["detail"])


@pytest.mark.parametrize("content", ['{"restaurant_id":3,"limit":100}', '{"broken":'])
def test_body_cannot_override_scope_or_page(http, content):
    client, state = http
    response = client.request("GET", PATH, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 200 and state.calls == [(1, 2, 50, None)]


@pytest.mark.parametrize("exception", [InventoryMovementHistoryError, InventoryReconciliationError])
def test_missing_or_foreign_ingredient_is_generic_404(http, exception):
    client, state = http
    state.failure = exception("ingredient_not_found")
    response = client.get(PATH)
    assert response.status_code == 404 and response.json() == {"detail": "Ingredient not found."}
    assert state.events == ["open", "close"]


@pytest.mark.parametrize("exception", [
    InventoryMovementHistoryError("private-invalid-metadata"),
    InventoryReconciliationError("private-invalid-history"),
    OperationalError("private-SQL", {}, Exception("private-credentials")),
    Inexact("private-arithmetic"),
    ValidationError.from_exception_data("private-model", []),
])
def test_failure_is_sanitized_and_next_request_recovers(http, caplog, exception):
    client, state = http
    state.failure = exception
    response = client.get(PATH, headers={"Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to read inventory movement history."}
    assert "private-" not in response.text + caplog.text
    assert type(exception).__name__ in caplog.text
    assert all(not r.exc_info for r in caplog.records)
    assert response.headers["access-control-allow-origin"] == ORIGIN
    state.failure = None
    assert client.get(PATH).status_code == 200
    assert state.events == ["open", "close", "open", "close"]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_write_methods_are_not_exposed(http, method):
    client, state = http
    assert client.request(method, PATH).status_code == 405
    assert not state.calls and not state.events


def test_cors_and_openapi_and_original_inventory_read(http, monkeypatch):
    client, state = http
    preflight = client.options(PATH, headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET"})
    assert preflight.status_code == 200 and not state.calls and not state.events
    document = client.get("/openapi.json").json()
    operation = document["paths"]["/api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history"]
    assert set(operation) == {"get"}
    assert "requestBody" not in operation["get"]
    assert {"200", "404", "422", "500"} <= set(operation["get"]["responses"])
    assert {(p["in"], p["name"]) for p in operation["get"]["parameters"]} == {
        ("path", "restaurant_id"), ("path", "ingredient_id"),
        ("query", "limit"), ("query", "before_movement_id"),
    }
    monkeypatch.setattr(inventory_api, "list_restaurant_inventory", lambda session, restaurant_id: [])
    assert client.get("/api/v1/restaurants/1/inventory").json() == []
    assert not state.calls
