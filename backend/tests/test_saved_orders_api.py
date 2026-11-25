"""Saved-order admission, pagination and account isolation without a live store.

Provider signatures are real in the concurrent-account check; database facts and
saved-order results are synthetic. These tests explicitly forbid connections.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import saved_orders as api
from app.api.dependencies import get_db
from app.core.cognito_token_verifier import InvalidCredential, VerificationUnavailable
from app.core.config import CorsSettings
from app.main import create_app, create_legacy_development_app
from app.schemas.saved_orders import SavedOrdersRead
from app.services import current_user
from test_current_user_api import HEADERS, no_network_or_database, setup as context_setup
from test_current_user_api_postgres import ISSUER, SyntheticRuntime, signed_access, signing_keys
from test_current_user_service import fact

PATH = "/api/v1/restaurants/1/orders/saved"
ORIGIN = "http://127.0.0.1:5173"
STAMP = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)


def order(identifier=20, status="open"):
    return dict(id=identifier, status=status, created_at=STAMP,
                completed_at=STAMP if status == "completed" else None)


def report(restaurant_id=1, limit=50, *, orders=None, cursor=None):
    return SavedOrdersRead(restaurant_id=restaurant_id, limit=limit,
                           orders=tuple(orders if orders is not None else [order()]),
                           next_before_order_id=cursor)


@pytest.fixture
def http(context_setup, monkeypatch):
    state = context_setup
    state.rows[0].update(user_restaurant_id=1, restaurant_id=1)
    state.calls, state.failure, state.result = [], None, None
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]),
                     auth_runtime=state.runtime, auth_session_factory=state.factory)

    def read(session, restaurant_id, *, limit=50, before_order_id=None):
        assert session is state.sessions[-1]
        state.calls.append((restaurant_id, limit, before_order_id))
        if state.failure is not None:
            raise state.failure
        return state.result if state.result is not None else report(restaurant_id, limit)

    app.dependency_overrides[get_db] = Mock(side_effect=AssertionError("Legacy store forbidden"))
    monkeypatch.setattr(api, "get_saved_orders_page", read)
    with TestClient(app, headers=HEADERS) as client:
        yield client, state
    for session in state.sessions:
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
    app.dependency_overrides[get_db].assert_not_called()


def assert_error(response, status, detail=None):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    if detail is not None:
        assert response.json() == {"detail": detail}
    if status == 401:
        assert response.headers["www-authenticate"] == "Bearer"


def test_exact_customer_fields_and_default_page(http):
    client, state = http
    response = client.get(PATH, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "limit": 50, "next_before_order_id": None,
        "orders": [{"id": 20, "status": "open", "created_at": "2026-01-15T18:00:00Z",
                    "completed_at": None}],
    }
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers
    assert state.calls == [(1, 50, None)]


def test_empty_page_is_not_missing_or_fabricated_sales(http):
    client, state = http
    state.result = report(orders=[])
    response = client.get(PATH)
    assert response.status_code == 200
    assert response.json()["orders"] == []
    assert response.json()["next_before_order_id"] is None
    assert "total" not in response.json() and "source" not in response.json()


def test_valid_bounded_cursor_and_maximum_restaurant_id(http):
    client, state = http
    state.rows[0].update(user_restaurant_id=2147483647, restaurant_id=2147483647)
    response = client.get(PATH.replace("/1/", "/2147483647/"),
                          params={"limit": "100", "before_order_id": "2147483647"})
    assert response.status_code == 200
    assert state.calls == [(2147483647, 100, 2147483647)]


@pytest.mark.parametrize("role", ["owner", "manager"])
def test_both_supported_roles_read_saved_orders(http, role):
    client, state = http
    state.rows[0]["role"] = role
    response = client.get(PATH, params={"limit": "1", "before_order_id": "21"})
    assert response.status_code == 200 and state.calls == [(1, 1, 21)]


@pytest.mark.parametrize("value", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_restaurant_rejected_before_order_read(http, value):
    client, state = http
    assert_error(client.get(PATH.replace("/1/", f"/{value}/")), 422)
    assert not state.calls


@pytest.mark.parametrize("params", [
    {"limit": "0"}, {"limit": "101"}, {"limit": "abc"}, {"limit": "1.5"},
    {"before_order_id": "0"}, {"before_order_id": "-1"},
    {"before_order_id": "2147483648"}, {"before_order_id": "abc"},
    {"before_order_id": "1.5"}, {"before_order_id": ""},
    {"restaurant_id": "3"}, {"actor_id": "1"}, {"status": "completed"},
    {"start_date": "2026-01-15"}, [("limit", "1"), ("limit", "1")],
    [("before_order_id", "20"), ("before_order_id", "19")], [("", "")],
])
def test_invalid_duplicate_or_unsupported_query_never_reads_orders(http, params):
    client, state = http
    assert_error(client.get(PATH, params=params), 422)
    assert not state.calls


@pytest.mark.parametrize("credential", ["", "Basic invalid", "Bearer  invalid"])
def test_malformed_credential_precedes_invalid_path_and_query(http, credential):
    client, state = http
    response = client.get(PATH.replace("/1/", "/invalid/") + "?unknown=private",
                          headers={"Authorization": credential})
    assert_error(response, 401, "Authentication required.")
    assert not state.calls and not state.events


@pytest.mark.parametrize("failure,status", [(InvalidCredential(), 401),
                                           (VerificationUnavailable(), 503)])
def test_provider_denials_do_not_open_store(http, failure, status):
    client, state = http
    state.runtime.verify.side_effect = failure
    assert_error(client.get(PATH), status)
    assert not state.sessions and not state.calls


@pytest.mark.parametrize("changes,foreign", [
    ({"role": "staff"}, False), ({"user_is_active": False}, False),
    ({"state": "disabled"}, False), ({}, True),
])
def test_eligibility_and_restaurant_denial_precede_query_validation(http, changes, foreign):
    client, state = http
    state.rows[0].update(changes)
    path = PATH.replace("/1/", "/3/") if foreign else PATH
    response = client.get(path + "?limit=invalid&unknown=private")
    assert_error(response, 403, "Access denied.")
    assert not state.calls


@pytest.mark.parametrize("changes", [
    {"role": "staff"}, {"state": "disabled"}, {"user_is_active": False},
    {"user_restaurant_id": 3, "restaurant_id": 3},
])
def test_next_page_rechecks_account_and_restaurant(http, changes):
    client, state = http
    assert client.get(PATH, params={"limit": "1"}).status_code == 200
    state.rows[0].update(changes)
    response = client.get(PATH, params={"limit": "1", "before_order_id": "20"})
    assert_error(response, 403, "Access denied.")
    assert state.calls == [(1, 1, None)] and len(state.sessions) == 2
    assert state.sessions[0] is not state.sessions[1]


def test_service_failure_is_sanitized_and_new_request_recovers(http, caplog):
    client, state = http
    state.failure = RuntimeError("private-order-diagnostics")
    response = client.get(PATH, headers={"Origin": ORIGIN})
    assert_error(response, 500, "Unable to read saved orders.")
    assert "private-order" not in response.text + caplog.text
    assert all(not record.exc_info for record in caplog.records)
    assert response.headers["access-control-allow-origin"] == ORIGIN
    state.failure = None
    assert client.get(PATH).status_code == 200
    assert len(state.calls) == len(state.sessions) == 2


@pytest.mark.parametrize("changes", [
    {"restaurant_id": 3}, {"limit": 1},
    {"orders": (order(10), order(20))},
    {"orders": (order(20), order(20))},
    {"orders": (dict(order(), status="private-unknown-status"),)},
    {"next_before_order_id": 19},
])
def test_invalid_service_result_is_not_disclosed(http, changes):
    client, state = http
    # Bypass construction deliberately: the HTTP boundary must not trust a
    # previously constructed service object with altered/inconsistent fields.
    values = dict(restaurant_id=1, limit=50, orders=(order(),), next_before_order_id=None)
    values.update(changes)
    state.result = SavedOrdersRead.model_construct(**values)
    response = client.get(PATH)
    assert_error(response, 500, "Unable to read saved orders.")
    assert "private-" not in response.text


def test_service_result_must_obey_requested_cursor(http):
    client, state = http
    response = client.get(PATH, params={"before_order_id": "20"})
    assert_error(response, 500, "Unable to read saved orders.")


@pytest.mark.parametrize("content", ['{"restaurant_id":3,"limit":100}', '{"broken":'])
def test_get_body_cannot_change_scope_or_pagination(http, content):
    client, state = http
    response = client.request("GET", PATH, content=content,
                              headers={"Content-Type": "application/json"})
    assert response.status_code == 200 and state.calls == [(1, 50, None)]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_no_write_method_uses_authentication_or_store(http, method):
    client, state = http
    assert client.request(method, PATH).status_code == 405
    assert not state.events and not state.calls


def test_missing_runtime_fails_closed():
    with TestClient(create_app()) as client:
        assert_error(client.get(PATH), 401, "Authentication required.")
        assert_error(client.get(PATH, headers=HEADERS), 503,
                     "Authentication service unavailable.")


@pytest.mark.parametrize("enabled", [False, True])
def test_bearer_preflight_is_opted_in_exact_path_and_get_only(enabled):
    settings = CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN],
                            cors_order_reads_enabled=enabled)
    headers = {"Origin": ORIGIN, "Access-Control-Request-Method": "GET",
               "Access-Control-Request-Headers": "Authorization"}
    with TestClient(create_app(settings)) as client:
        response = client.options(PATH, headers=headers)
        assert response.status_code == (200 if enabled else 400)
        for path in (PATH + "/", PATH.replace("/1/", "/2147483648/"),
                     PATH.replace("/saved", ""), PATH.replace("/saved", "/20"),
                     "/api/v1/auth/me", "/api/v1/restaurants/1/inventory/low-stock"):
            assert client.options(path, headers=headers).status_code == 400
        assert client.options(PATH, headers=dict(headers, **{
            "Access-Control-Request-Method": "POST"})).status_code == 400
        assert client.options(PATH, headers=dict(headers, Origin="https://untrusted.example")).status_code == 400
        assert "access-control-allow-credentials" not in response.headers


def test_openapi_explicit_saved_contract_keeps_legacy_collection_unregistered(http):
    client, state = http
    document = client.app.openapi()
    path = document["paths"]["/api/v1/restaurants/{restaurant_id}/orders/saved"]
    assert set(path) == {"get"}
    operation = path["get"]
    assert "requestBody" not in operation
    assert {"200", "401", "403", "422", "500", "503"} <= set(operation["responses"])
    assert {(p["in"], p["name"]) for p in operation["parameters"]} == {
        ("path", "restaurant_id"), ("query", "limit"), ("query", "before_order_id"),
    }
    assert "/api/v1/restaurants/{restaurant_id}/orders" not in document["paths"]
    assert client.get(PATH.replace("/saved", "")).status_code == 404
    legacy = create_legacy_development_app(CorsSettings(_env_file=None))
    assert "/api/v1/restaurants/{restaurant_id}/orders" in legacy.openapi()["paths"]
    assert not state.calls and not state.events


def test_concurrent_signed_managers_never_share_order_context(monkeypatch, signing_keys):
    rows = {
        subject: fact(issuer=ISSUER, subject=subject, link_id=identifier,
                      link_user_id=identifier, user_id=identifier,
                      user_restaurant_id=restaurant, restaurant_id=restaurant)
        for subject, identifier, restaurant in (("Alpha", 1, 11), ("Beta", 2, 22))
    }
    before = deepcopy(rows)
    identities = {subject: SimpleNamespace(issuer=ISSUER, subject=subject) for subject in rows}
    runtime = SyntheticRuntime(ISSUER, signing_keys[0], [])
    tokens = {subject: signed_access(signing_keys[0], identity)
              for subject, identity in identities.items()}
    engine = create_engine("sqlite://")  # Construction only; connection guard stays active.
    barrier, sessions, reads = threading.Barrier(2), [], []

    def factory():
        session = Session(engine)
        session.info["owner_thread"] = threading.get_ident()
        session.commit = Mock(side_effect=AssertionError("read must not commit"))
        session.flush = Mock(side_effect=AssertionError("read must not flush"))
        session.rollback = Mock()
        session.close = Mock()
        sessions.append(session)
        return session

    def context(session, issuer, subject):
        assert issuer == ISSUER and subject in rows
        session.info["subject"] = subject
        barrier.wait(timeout=10)
        return [dict(rows[subject])]

    def read(session, restaurant_id, *, limit=50, before_order_id=None):
        subject = session.info["subject"]
        assert rows[subject]["restaurant_id"] == restaurant_id
        assert session.info["owner_thread"] == threading.get_ident()
        reads.append((subject, restaurant_id))
        return report(restaurant_id, limit, orders=[order(restaurant_id)])

    monkeypatch.setattr(current_user, "get_current_user_rows", context)
    monkeypatch.setattr(api, "get_saved_orders_page", read)
    application = create_app(auth_runtime=runtime, auth_session_factory=factory)
    with TestClient(application) as client:
        def manager(subject, own, foreign):
            headers = {"Authorization": "Bearer " + tokens[subject]}
            own_response = client.get(PATH.replace("/1/", f"/{own}/"), headers=headers)
            assert own_response.status_code == 200
            assert own_response.json()["restaurant_id"] == own
            assert own_response.json()["orders"][0]["id"] == own
            foreign_response = client.get(PATH.replace("/1/", f"/{foreign}/"), headers=headers)
            assert_error(foreign_response, 403, "Access denied.")

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(manager, subject, own, foreign)
                       for subject, own, foreign in (("Alpha", 11, 22), ("Beta", 22, 11))]
            for future in futures:
                future.result(timeout=20)
    assert sorted(reads) == [("Alpha", 11), ("Beta", 22)]
    assert rows == before and len(sessions) == 4
    assert len({id(session) for session in sessions}) == 4
    for session in sessions:
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
