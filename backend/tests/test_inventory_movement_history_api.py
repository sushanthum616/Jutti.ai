"""HTTP contract boundaries; database snapshot behavior is tested separately."""
from datetime import datetime, timezone
from decimal import Decimal, Inexact

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.api import inventory as inventory_api
from app.api import inventory_movement_history as api
from app.api.dependencies import get_db
from app.core.cognito_token_verifier import InvalidCredential, VerificationUnavailable
from app.core.config import CorsSettings
from app.main import create_app, create_legacy_development_app
from app.schemas.inventory_movement_history import InventoryMovementHistoryRead
from app.services.inventory_movement_history import InventoryMovementHistoryError
from app.services.inventory_reconciliation import InventoryReconciliationError
from test_current_user_api import HEADERS, no_network_or_database, setup as context_setup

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
def http(context_setup, monkeypatch):
    state = context_setup
    state.rows[0].update(user_restaurant_id=1, restaurant_id=1)
    state.calls, state.failure = [], None
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]),
                     auth_runtime=state.runtime, auth_session_factory=state.factory)

    def read(session, restaurant_id, ingredient_id, *, limit=50, before_movement_id=None):
        assert session is state.sessions[-1]
        assert not session.in_transaction()
        session.rollback.assert_called_once_with()
        state.calls.append((restaurant_id, ingredient_id, limit, before_movement_id))
        if state.failure is not None:
            raise state.failure
        return report(restaurant_id, ingredient_id, limit)

    def legacy_database():
        yield object()

    app.dependency_overrides[get_db] = legacy_database
    monkeypatch.setattr(api, "get_inventory_movement_history", read)
    with TestClient(app, headers=HEADERS) as client:
        yield client, state


def events(state):
    return [name for name, _ in state.events]


_SUCCESS_EVENTS = ["verify", "factory", "read", "rollback", "rollback", "close"]
_DENIAL_EVENTS = ["verify", "factory", "read", "rollback", "close"]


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
    assert state.calls == [(1, 2, 50, None)] and events(state) == _SUCCESS_EVENTS
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_valid_page_parameters_and_maximum_path_ids(http):
    client, state = http
    state.rows[0].update(user_restaurant_id=2147483647, restaurant_id=2147483647)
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
def test_unsupported_or_duplicate_queries_reject_before_report(http, params):
    client, state = http
    response = client.get(PATH, params=params)
    assert response.status_code == 422 and not state.calls and events(state) == _DENIAL_EVENTS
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
    assert events(state) == _SUCCESS_EVENTS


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
    assert events(state) == _SUCCESS_EVENTS * 2


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_write_methods_are_not_exposed(http, method):
    client, state = http
    assert client.request(method, PATH).status_code == 405
    assert not state.calls and not state.events


def test_cors_and_openapi_and_excluded_legacy_inventory(http):
    client, state = http
    preflight = client.options(PATH, headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET"})
    assert preflight.status_code == 200 and not state.calls and not state.events
    document = client.app.openapi()
    operation = document["paths"]["/api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history"]
    assert set(operation) == {"get"}
    assert "requestBody" not in operation["get"]
    assert {"200", "401", "403", "404", "422", "500", "503"} <= set(operation["get"]["responses"])
    assert {(p["in"], p["name"]) for p in operation["get"]["parameters"]} == {
        ("path", "restaurant_id"), ("path", "ingredient_id"),
        ("query", "limit"), ("query", "before_movement_id"),
    }
    assert client.get("/api/v1/restaurants/1/inventory").status_code == 404
    assert not state.calls and not state.events


def test_original_inventory_read_requires_explicit_legacy_factory(http, monkeypatch):
    client, state = http
    legacy = create_legacy_development_app(CorsSettings(_env_file=None))
    legacy.dependency_overrides[get_db] = client.app.dependency_overrides[get_db]
    monkeypatch.setattr(inventory_api, "list_restaurant_inventory", lambda session, restaurant_id: [])
    with TestClient(legacy) as legacy_client:
        assert legacy_client.get("/api/v1/restaurants/1/inventory").json() == []
    assert not state.calls


@pytest.mark.parametrize("credential", ["", "Basic invalid", "Bearer  invalid"])
def test_malformed_auth_precedes_path_and_query_validation(http, credential):
    client, state = http
    response = client.get(PATH.replace("/1/", "/invalid/") + "?unknown=private",
                          headers={"Authorization": credential})
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required."}
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["cache-control"] == "no-store"
    assert not state.events and not state.calls


@pytest.mark.parametrize(("failure", "status"), [(InvalidCredential(), 401),
                                                  (VerificationUnavailable(), 503)])
def test_verifier_denial_never_opens_a_session(http, failure, status):
    client, state = http
    state.runtime.verify.side_effect = failure
    response = client.get(PATH)
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert not state.sessions and not state.calls


@pytest.mark.parametrize(("changes", "path"), [
    ({"role": "staff"}, PATH), ({"user_is_active": False}, PATH),
    ({"state": "disabled"}, PATH), ({}, PATH.replace("/1/", "/3/")),
])
def test_role_or_scope_denial_precedes_ingredient_and_query_lookup(http, changes, path):
    client, state = http
    state.rows[0].update(changes)
    response = client.get(path.replace("/2/", "/invalid/") + "?unknown=private")
    assert response.status_code == 403
    assert response.json() == {"detail": "Access denied."}
    assert response.headers["cache-control"] == "no-store"
    assert not state.calls and events(state) == _DENIAL_EVENTS


def test_missing_runtime_fails_closed():
    with TestClient(create_app()) as client:
        assert client.get(PATH).status_code == 401
        assert client.get(PATH, headers=HEADERS).status_code == 503


def test_failed_admission_rollback_prevents_report_read(http, monkeypatch):
    client, state = http
    from app.services import current_user
    read = current_user.get_current_user_rows

    def fail_after_context(session, issuer, subject):
        rows = read(session, issuer, subject)
        session.rollback.side_effect = RuntimeError("private rollback failure")
        return rows

    monkeypatch.setattr(current_user, "get_current_user_rows", fail_after_context)
    response = client.get(PATH)
    assert response.status_code == 503 and not state.calls
    assert "private rollback failure" not in response.text
    assert state.sessions[0].rollback.call_count == 2
    state.sessions[0].close.assert_called_once_with()


@pytest.mark.parametrize("enabled", [False, True])
def test_history_bearer_preflight_is_independent_and_path_scoped(enabled):
    settings = CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN],
                            cors_movement_history_enabled=enabled)
    headers = {"Origin": ORIGIN, "Access-Control-Request-Method": "GET",
               "Access-Control-Request-Headers": "Authorization"}
    with TestClient(create_app(settings)) as client:
        assert client.options(PATH, headers=headers).status_code == (200 if enabled else 400)
        for path in (PATH.replace("/2/", "/2147483648/"), PATH + "/",
                     PATH.replace("/history", "/waste"),
                     "/api/v1/restaurants/1/inventory/low-stock", "/api/v1/auth/me"):
            assert client.options(path, headers=headers).status_code == 400
        assert client.options(PATH, headers=dict(headers, **{
            "Access-Control-Request-Method": "POST"})).status_code == 400


@pytest.mark.parametrize("role", ["owner", "manager"])
def test_each_eligible_role_can_read_with_fresh_admission(http, role):
    client, state = http
    state.rows[0]["role"] = role
    response = client.get(PATH, params={"limit": "1", "before_movement_id": "20"})
    assert response.status_code == 200
    assert state.calls == [(1, 2, 1, 20)]
    assert events(state) == _SUCCESS_EVENTS


@pytest.mark.parametrize("changes", [
    {"role": "staff"}, {"state": "disabled"}, {"user_is_active": False},
    {"user_restaurant_id": 3, "restaurant_id": 3},
])
def test_next_page_rechecks_account_before_history_read(http, changes):
    client, state = http
    assert client.get(PATH, params={"limit": "1"}).status_code == 200
    state.rows[0].update(changes)
    response = client.get(PATH, params={"limit": "1", "before_movement_id": "20"})
    assert response.status_code == 403
    assert response.json() == {"detail": "Access denied."}
    assert state.calls == [(1, 2, 1, None)]
    assert len(state.sessions) == 2 and state.sessions[0] is not state.sessions[1]
    assert events(state) == _SUCCESS_EVENTS + _DENIAL_EVENTS
