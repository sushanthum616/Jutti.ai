"""Offline low-stock authorization, ordering and owned-session regressions."""
import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.api.auth as auth
import app.api.inventory_low_stock as endpoint
import app.services.current_user as context_service
from app.core.cognito_token_verifier import InvalidCredential, VerificationUnavailable
from app.main import create_app
from app.schemas.inventory_low_stock import InventoryLowStockRead
from test_current_user_api import (
    HEADERS, IDENTITY, no_network_or_database, setup as context_setup,
)
from test_current_user_service import fact
from test_inventory_low_stock_api import fact as stock_fact
from test_cognito_runtime import inputs, install_transport, signed_token

PATH = "/api/v1/restaurants/2/inventory/low-stock"


@pytest.fixture
def setup(context_setup, monkeypatch):
    state = context_setup
    state.reports = []

    def execute(session, statement, **kwargs):
        assert statement.is_select and not session.autoflush
        state.reports.append((session, threading.get_ident()))
        result = Mock()
        result.mappings.side_effect = lambda: iter([stock_fact(selected_restaurant_id=2)])
        return result

    monkeypatch.setattr(Session, "execute", execute)
    return state


def check(response, status):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert response.headers.get("www-authenticate") == ("Bearer" if status == 401 else None)
    if status != 200:
        detail = ("Unable to assess inventory low stock." if status == 500
                  else auth._DETAILS[status])
        assert response.json() == {"detail": detail}


@pytest.mark.parametrize("role", ["owner", "manager"])
def test_allowed_roles_share_fresh_owned_session_and_worker(setup, role):
    setup.rows[0]["role"] = role
    with TestClient(setup.app) as client:
        for _ in range(2):
            response = client.get(PATH, headers=HEADERS)
            check(response, 200)
            assert response.json() == {"restaurant_id": 2,
                "calculation_basis": "saved_stock_and_configured_thresholds", "ingredients": []}
    assert len(setup.sessions) == 2 and setup.sessions[0] is not setup.sessions[1]
    assert [session for session, _ in setup.reports] == setup.sessions
    assert len({thread for _, thread in setup.events} | {thread for _, thread in setup.reports}) == 1
    assert [name for name, _ in setup.events] == ["verify", "factory", "read", "rollback", "close"] * 2
    for session in setup.sessions:
        session.commit.assert_not_called()
        session.flush.assert_not_called()
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()


@pytest.mark.parametrize("credential", [None, "", "Basic secret", "Bearer", "Bearer  token",
    "Bearer token ", "Bearer token,other", "Bearer " + "a" * 16385])
def test_credentials_precede_path_query_context_and_report(setup, credential):
    headers = {} if credential is None else {"Authorization": credential}
    with TestClient(setup.app) as client:
        check(client.get(PATH.replace("/2/", "/invalid/") + "?secret=value", headers=headers), 401)
    assert not setup.events and not setup.reports


@pytest.mark.parametrize("headers", [
    [("authorization", "Bearer a"), ("authorization", "Bearer b")],
    [("Authorization", "Bearer a"), ("AUTHORIZATION", "Bearer b")],
])
def test_duplicate_credentials_denied_before_verification(setup, headers):
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=headers), 401)
    assert not setup.events and not setup.reports


@pytest.mark.parametrize("failure,status", [(InvalidCredential(), 401),
    (VerificationUnavailable(), 503), (RuntimeError("private verifier"), 500)])
def test_verification_precedes_invalid_input(setup, failure, status):
    setup.runtime.verify.side_effect = failure
    with TestClient(setup.app) as client:
        check(client.get(PATH.replace("/2/", "/bad/") + "?secret=x", headers=HEADERS), status)
    assert not setup.sessions and not setup.reports


@pytest.mark.parametrize("changes,status", [({"role": "staff"}, 403),
    ({"role": "admin"}, 403), ({"state": "disabled"}, 403),
    ({"user_is_active": False}, 403), ({"currency": "bad"}, 500),
    ({"restaurant_id": None}, 500)])
def test_context_and_role_precede_path_and_query(setup, changes, status):
    setup.rows[0].update(changes)
    with TestClient(setup.app) as client:
        check(client.get(PATH.replace("/2/", "/bad/") + "?secret=x", headers=HEADERS), status)
    assert not setup.reports
    setup.sessions[0].rollback.assert_called_once()
    setup.sessions[0].close.assert_called_once()


@pytest.mark.parametrize("rows,status", [([], 403), ([fact(), fact()], 500)])
def test_unmapped_or_ambiguous_identity_never_reads_report(setup, rows, status):
    setup.rows[:] = [dict(row, issuer=IDENTITY.issuer, subject=IDENTITY.subject) for row in rows]
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), status)
    assert not setup.reports


@pytest.mark.parametrize("restaurant_id", [1, 3, 2147483647])
def test_foreign_scope_has_identical_denial_without_report_lookup(setup, restaurant_id):
    with TestClient(setup.app) as client:
        check(client.get(PATH.replace("/2/", f"/{restaurant_id}/") + "?private=x", headers=HEADERS), 403)
    assert not setup.reports


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "bad", "2.5"])
def test_invalid_path_after_context_before_report(setup, identifier):
    with TestClient(setup.app) as client:
        check(client.get(PATH.replace("/2/", f"/{identifier}/"), headers=HEADERS), 422)
    assert not setup.reports and len(setup.sessions) == 1


@pytest.mark.parametrize("identifier", ["02", "+2", "2.0"])
def test_path_uses_integer_coercion_without_lexical_restriction(setup, identifier):
    with TestClient(setup.app) as client:
        check(client.get(PATH.replace("/2/", f"/{identifier}/"), headers=HEADERS), 200)
    assert len(setup.reports) == 1


@pytest.mark.parametrize("query", ["?role=owner", "?status=low&status=high", "?="])
def test_query_rejected_after_context_before_report(setup, query):
    with TestClient(setup.app) as client:
        check(client.get(PATH + query, headers=HEADERS), 422)
    assert not setup.reports and len(setup.sessions) == 1


@pytest.mark.parametrize("body", [b"malformed{", b'{"role":"owner","restaurant_id":1}'])
def test_get_body_is_ignored(setup, body):
    with TestClient(setup.app) as client:
        check(client.request("GET", PATH, headers=HEADERS, content=body), 200)
    assert len(setup.reports) == 1


def test_fresh_role_membership_and_link_facts_each_request(setup):
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 200)
        setup.rows[0]["role"] = "staff"
        check(client.get(PATH, headers=HEADERS), 403)
        setup.rows[0].update(role="manager", restaurant_id=3, user_restaurant_id=3)
        check(client.get(PATH, headers=HEADERS), 403)
        setup.rows[0].update(restaurant_id=2, user_restaurant_id=2, state="disabled")
        check(client.get(PATH, headers=HEADERS), 403)
        setup.rows.clear()
        check(client.get(PATH, headers=HEADERS), 403)
    assert len(setup.sessions) == 5 and len(setup.reports) == 1


@pytest.mark.parametrize("method", ["rollback", "close"])
@pytest.mark.parametrize("denied", [False, True])
def test_cleanup_failure_overrides_success_or_denial(setup, method, denied):
    original = setup.factory

    def factory():
        session = original()
        getattr(session, method).side_effect = RuntimeError("private cleanup")
        return session

    if denied:
        setup.rows[0]["role"] = "staff"
    with TestClient(create_app(auth_runtime=setup.runtime, auth_session_factory=factory)) as client:
        check(client.get(PATH, headers=HEADERS), 503)
    setup.sessions[0].close.assert_called_once()


def test_report_serialization_failure_is_sanitized_and_cleaned(setup, monkeypatch):
    def serialize_failure(*args, **kwargs):
        setup.sessions[0].rollback.assert_not_called()
        setup.sessions[0].close.assert_not_called()
        raise ValueError("private payload")

    monkeypatch.setattr(InventoryLowStockRead, "model_dump", serialize_failure)
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    setup.sessions[0].rollback.assert_called_once()
    setup.sessions[0].close.assert_called_once()


@pytest.mark.parametrize("model_name,kind", [(name, kind)
    for name in ["UserIdentityLink", "User", "Restaurant", "Ingredient", "Inventory", "InventoryThreshold"]
    for kind in ["model", "table"]] + [("Ingredient", "routing")])
def test_incompatible_session_bindings_rejected_before_sql(setup, model_name, kind):
    import app.models as models
    model = getattr(models, model_name)
    session = setup.factory()
    if kind == "routing":
        session.get_bind = lambda *args, **kwargs: session.bind
    else:
        session.bind_mapper(model if kind == "model" else model.__table__,
                            create_engine("sqlite://"))
    with TestClient(create_app(auth_runtime=setup.runtime, auth_session_factory=lambda: session)) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    assert not setup.reports and not any(name == "read" for name, _ in setup.events)
    session.rollback.assert_not_called()
    session.close.assert_not_called()


@pytest.mark.parametrize("runtime,factory", [(None, None), (None, lambda: None),
    (SimpleNamespace(verify=lambda token: IDENTITY), None)])
def test_no_configuration_fallback_even_with_legacy_dependency(runtime, factory):
    from app.api.dependencies import get_db
    app = create_app(auth_runtime=runtime, auth_session_factory=factory)
    app.dependency_overrides[get_db] = Mock(side_effect=AssertionError("legacy dependency forbidden"))
    with TestClient(app) as client:
        check(client.get(PATH), 401)
        check(client.get(PATH, headers=HEADERS), 503)


def test_real_rs256_runtime_and_actual_resolver(setup, monkeypatch):
    from app.core.cognito_runtime import build_cognito_runtime
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    seen, _, _ = install_transport(monkeypatch, key)
    runtime = build_cognito_runtime(**inputs())
    with TestClient(create_app(auth_runtime=runtime, auth_session_factory=setup.factory)) as client:
        check(client.get(PATH, headers={"Authorization": "Bearer " + signed_token(key)}), 200)
    assert len(seen) == 1 and len(setup.reports) == 1


@pytest.mark.parametrize("stage", ["verify", "resolve", "report", "rollback", "close"])
def test_process_controls_preserved_with_owned_cleanup(setup, monkeypatch, stage):
    failure = KeyboardInterrupt()
    if stage == "verify":
        setup.runtime.verify.side_effect = failure
    elif stage == "resolve":
        monkeypatch.setattr(auth, "resolve_current_user", Mock(side_effect=failure))
    elif stage == "report":
        monkeypatch.setattr(endpoint, "get_inventory_low_stock", Mock(side_effect=failure))
    original = setup.factory

    def factory():
        session = original()
        if stage in {"rollback", "close"}:
            getattr(session, stage).side_effect = failure
        return session

    with pytest.raises(KeyboardInterrupt) as caught:
        endpoint._read("synthetic-token", setup.runtime, factory, "2", b"")
    assert caught.value is failure
    if stage != "verify":
        setup.sessions[0].rollback.assert_called_once()
        setup.sessions[0].close.assert_called_once()
    else:
        assert not setup.sessions


def test_request_body_is_never_consumed_and_operation_runs_off_loop(setup):
    async def run():
        loop_thread = threading.get_ident()
        sent = []

        async def receive():
            pytest.fail("Low-stock must not consume the ignored GET body")

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": "GET", "scheme": "http", "path": PATH, "raw_path": PATH.encode(),
            "query_string": b"", "headers": [(b"authorization", b"Bearer synthetic-token")],
            "server": ("test", 80), "client": ("test", 123)}
        await setup.app(scope, receive, send)
        assert sent[0]["status"] == 200
        assert setup.reports[0][1] != loop_thread
        assert {thread for _, thread in setup.events} == {setup.reports[0][1]}

    asyncio.run(run())


def test_inflight_request_uses_admission_snapshot_next_request_rechecks(setup, monkeypatch):
    original_read = context_service.get_current_user_rows

    def read(session, issuer, subject):
        snapshot = [dict(row) for row in original_read(session, issuer, subject)]
        setup.rows[0]["role"] = "staff"
        return snapshot

    monkeypatch.setattr(context_service, "get_current_user_rows", read)
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 200)
        check(client.get(PATH, headers=HEADERS), 403)
    assert len(setup.reports) == 1 and len(setup.sessions) == 2


def test_same_app_runtime_and_context_do_not_grant_staff_report_access(setup):
    setup.rows[0]["role"] = "staff"
    with TestClient(setup.app) as client:
        me = client.get("/api/v1/auth/me", headers=HEADERS)
        assert me.status_code == 200 and me.json()["user"]["role"] == "staff"
        check(client.get(PATH, headers=HEADERS), 403)
    assert setup.runtime.verify.call_count == 2
    assert len(setup.sessions) == 2 and not setup.reports


def test_auth_header_cors_permission_remains_scoped_to_me(setup):
    from app.core.config import CorsSettings
    origin = "http://127.0.0.1:5173"
    settings = CorsSettings(_env_file=None, cors_allowed_origins=[origin],
                            cors_auth_context_enabled=True)
    app = create_app(settings, auth_runtime=setup.runtime, auth_session_factory=setup.factory)
    with TestClient(app) as client:
        headers = {"Origin": origin, "Access-Control-Request-Method": "GET",
                   "Access-Control-Request-Headers": "authorization"}
        assert client.options("/api/v1/auth/me", headers=headers).status_code == 200
        assert client.options(PATH, headers=headers).status_code == 400
    assert not setup.events and not setup.reports


def test_invalid_borrowed_session_is_not_cleaned_or_queried(setup):
    session = setup.factory()
    transaction = session.begin()
    try:
        with TestClient(create_app(auth_runtime=setup.runtime,
                                   auth_session_factory=lambda: session)) as client:
            check(client.get(PATH, headers=HEADERS), 500)
        session.rollback.assert_not_called()
        session.close.assert_not_called()
        assert session.in_transaction() and not setup.reports
        assert not any(name == "read" for name, _ in setup.events)
    finally:
        transaction.rollback()


def test_ascii_and_exact_token_limit(setup):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=setup.app),
                                     base_url="http://synthetic") as client:
            for value, status in [(b"Bearer bad\xff", 401),
                                  (b"Bearer " + b"x" * 16384, 200)]:
                check(await client.get(PATH, headers=[(b"authorization", value)]), status)
    asyncio.run(run())
    assert len(setup.reports) == 1
