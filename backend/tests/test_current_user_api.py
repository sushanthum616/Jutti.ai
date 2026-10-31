"""Synthetic HTTP boundary checks; no live provider, provisioning or database."""
import asyncio
import socket
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.api.auth as auth
import app.services.current_user as service
from app.core.cognito_token_verifier import (
    InvalidCredential, TokenPolicyInvalid, VerificationUnavailable, VerifiedCognitoIdentity,
)
from app.main import create_app
from app.schemas.current_user import CurrentUserRead
from test_cognito_runtime import inputs, install_transport, signed_token, PROFILE
from test_current_user_service import fact

IDENTITY = VerifiedCognitoIdentity(PROFILE.issuer, "synthetic-subject")
PATH = "/api/v1/auth/me"
HEADERS = {"Authorization": "Bearer synthetic-token"}


@pytest.fixture(autouse=True)
def no_network_or_database(monkeypatch):
    original_socket = socket.socket

    def guarded_socket(family=socket.AF_INET, *args, **kwargs):
        if family != socket.AF_UNIX:
            pytest.fail("Internet sockets forbidden in synthetic HTTP tests")
        return original_socket(family, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Database/network connection forbidden")

    monkeypatch.setattr(socket, "socket", guarded_socket)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    monkeypatch.setattr(Engine, "raw_connection", forbidden)


@pytest.fixture
def setup(monkeypatch):
    sessions, events = [], []
    rows = [fact(issuer=IDENTITY.issuer, subject=IDENTITY.subject)]
    engine = create_engine("sqlite://")  # Construction only; guarded against connect.

    def factory():
        events.append(("factory", threading.get_ident()))
        session = Session(engine)
        session.rollback = Mock(side_effect=lambda: events.append(("rollback", threading.get_ident())))
        session.close = Mock(side_effect=lambda: events.append(("close", threading.get_ident())))
        session.commit = Mock(side_effect=AssertionError("commit forbidden"))
        session.flush = Mock(side_effect=AssertionError("flush forbidden"))
        sessions.append(session)
        return session

    def read(session, issuer, subject):
        events.append(("read", threading.get_ident()))
        assert (issuer, subject) == (IDENTITY.issuer, IDENTITY.subject)
        assert not session.in_transaction()
        assert not session.new and not session.dirty and not session.deleted
        return list(rows)

    def verify(token):
        events.append(("verify", threading.get_ident()))
        return IDENTITY

    monkeypatch.setattr(service, "get_current_user_rows", read)
    runtime = SimpleNamespace(verify=Mock(side_effect=verify))
    app = create_app(auth_runtime=runtime, auth_session_factory=factory)
    return SimpleNamespace(app=app, runtime=runtime, factory=factory, sessions=sessions,
                           events=events, rows=rows)


def check(response, status):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    if status != 200:
        assert response.json() == {"detail": auth._DETAILS[status]}
    assert response.headers.get("www-authenticate") == ("Bearer" if status == 401 else None)


@pytest.mark.parametrize("credential", [None, "", "Bearer", "Bearer ", "Basic secret",
    " Bearer token", "Bearer token ", "Bearer  token", "Bearer\ttoken", "Bearer to ken",
    "Bearer token,other", "Bearer token,Bearer other", "Bearer a\tb", "Bearer a\nb",
    "Bearer " + "a" * 16385])
def test_malformed_credentials_before_everything(setup, credential):
    headers = {} if credential is None else {"authorization": credential}
    with TestClient(setup.app) as client:
        check(client.request("GET", PATH + "?private=secret", headers=headers, content=b"secret"), 401)
    assert not setup.events and not setup.sessions


@pytest.mark.parametrize("headers", [
    [("authorization", "Bearer a"), ("authorization", "Bearer b")],
    [("Authorization", "Bearer a"), ("AUTHORIZATION", "Bearer b")],
])
def test_duplicate_headers(setup, headers):
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=headers), 401)
    assert not setup.events


@pytest.mark.parametrize("scheme", ["Bearer", "bearer", "bEaReR"])
def test_success_exact_fields_cleanup_and_fresh_reads(setup, scheme):
    with TestClient(setup.app) as client:
        response = client.get(PATH, headers={"Authorization": scheme + " synthetic-token"})
        check(response, 200)
        assert response.json() == {"user": {"id": 1, "name": " Alice ", "role": "manager"},
            "restaurant": {"id": 2, "name": " Cafe ", "currency": "USD", "timezone": "UTC"}}
        setup.rows[0] = dict(setup.rows[0], role="staff", restaurant_id=3, user_restaurant_id=3)
        again = client.get(PATH, headers=HEADERS)
        check(again, 200)
        assert again.json()["user"]["role"] == "staff"
        assert again.json()["restaurant"]["id"] == 3
    assert len(setup.sessions) == 2 and setup.sessions[0] is not setup.sessions[1]
    assert [event for event, _ in setup.events] == ["verify", "factory", "read", "rollback", "close"] * 2
    for session in setup.sessions:
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
        assert not session.new and not session.dirty and not session.deleted


@pytest.mark.parametrize("failure,status", [(InvalidCredential(), 401), (TokenPolicyInvalid(), 503),
    (VerificationUnavailable(), 503), (RuntimeError("sensitive"), 500)])
def test_verifier_errors_no_session(setup, failure, status):
    setup.runtime.verify.side_effect = failure
    with TestClient(setup.app) as client:
        check(client.request("GET", PATH + "?secret=value", headers=HEADERS, content=b"secret"), status)
    assert not setup.sessions


@pytest.mark.parametrize("runtime,factory", [(None, None), (None, lambda: None),
    (SimpleNamespace(verify=lambda token: IDENTITY), None)])
def test_missing_prerequisites(runtime, factory):
    with TestClient(create_app(auth_runtime=runtime, auth_session_factory=factory)) as client:
        check(client.get(PATH), 401)
        check(client.get(PATH, headers=HEADERS), 503)


@pytest.mark.parametrize("changes,status", [({"state": "disabled"}, 403),
    ({"user_is_active": False}, 403), ({"role": "admin"}, 403),
    ({"role": "Manager"}, 403), ({"restaurant_id": None}, 500), ({"currency": "bad"}, 500)])
@pytest.mark.parametrize("unsupported", [False, True])
def test_snapshot_denials_and_context_before_input(setup, changes, status, unsupported):
    setup.rows[0] = dict(setup.rows[0], **changes)
    with TestClient(setup.app) as client:
        check(client.request("GET", PATH + ("?secret=value" if unsupported else ""),
                             headers=HEADERS, content=b"secret" if unsupported else b""), status)
    assert len(setup.sessions) == 1
    setup.sessions[0].close.assert_called_once()


@pytest.mark.parametrize("failure,status", [(service.CurrentUserInputError(), 500),
    (service.CurrentUserSessionError(), 500), (service.CurrentUserUnavailable(), 503),
    (service.CurrentUserInconsistent(), 500), (service.CurrentUserAccessDenied(), 403),
    (ValueError("secret"), 500)])
def test_resolver_error_mapping(setup, monkeypatch, failure, status):
    monkeypatch.setattr(auth, "resolve_current_user", Mock(side_effect=failure))
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), status)
    setup.sessions[0].rollback.assert_called_once()
    setup.sessions[0].close.assert_called_once()


@pytest.mark.parametrize("body,query", [(b"secret", ""), (b"", "?role=owner"), (b"{}", "?secret=x")])
def test_unsupported_input_only_after_resolution(setup, body, query):
    with TestClient(setup.app) as client:
        check(client.request("GET", PATH + query, headers=HEADERS, content=body), 422)
    assert [name for name, _ in setup.events] == ["verify", "factory", "read", "rollback", "close"]


@pytest.mark.parametrize("method", ["rollback", "close"])
def test_cleanup_failure_is_closed(setup, method):
    original = setup.factory

    def factory():
        session = original()
        getattr(session, method).side_effect = RuntimeError("sensitive cleanup")
        return session

    app = create_app(auth_runtime=setup.runtime, auth_session_factory=factory)
    with TestClient(app) as client:
        check(client.get(PATH, headers=HEADERS), 503)
    setup.sessions[0].close.assert_called_once()


def test_invalid_verifier_result_no_session(setup):
    setup.runtime.verify.return_value = {"issuer": "spoof"}
    setup.runtime.verify.side_effect = None
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    assert not setup.sessions


def test_response_validation_sanitized(setup, monkeypatch):
    monkeypatch.setattr(auth, "resolve_current_user", lambda *args: CurrentUserRead.model_construct(
        user={"id": -1, "name": "secret", "role": "admin"}, restaurant={}))
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    setup.sessions[0].close.assert_called_once()


def test_factory_outage_and_app_isolation(setup):
    with TestClient(create_app(auth_runtime=setup.runtime, auth_session_factory=Mock(
            side_effect=RuntimeError("secret store")))) as client:
        check(client.get(PATH, headers=HEADERS), 503)
    with TestClient(create_app()) as client:
        check(client.get(PATH, headers=HEADERS), 503)
    assert not setup.sessions


@pytest.mark.parametrize("chunks,expected_reads,status", [([b"", b"secret", b"unread"], 2, 422),
    ([b"", b""], 2, 200)])
def test_stream_bounded_and_worker_thread(setup, chunks, expected_reads, status):
    async def run():
        loop_thread = threading.get_ident()
        reads, sent = [], []
        messages = iter(chunks)

        async def receive():
            chunk = next(messages)
            reads.append(chunk)
            return {"type": "http.request", "body": chunk, "more_body": len(reads) < len(chunks)}

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": "GET", "scheme": "http", "path": PATH, "raw_path": PATH.encode(),
            "query_string": b"", "headers": [(b"Authorization", b"Bearer synthetic-token")],
            "server": ("test", 80), "client": ("test", 123)}
        await setup.app(scope, receive, send)
        assert sent[0]["status"] == status
        assert len(reads) == expected_reads
        assert len({thread for _, thread in setup.events}) == 1
        assert setup.events[0][1] != loop_thread

    asyncio.run(run())


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.mark.parametrize("mode", ["valid", "bad_signature", "expired"])
def test_real_runtime_synthetic_signature_and_actual_resolver(setup, monkeypatch, signing_key, mode):
    from app.core.cognito_runtime import build_cognito_runtime
    seen, _, _ = install_transport(monkeypatch, signing_key)
    runtime = build_cognito_runtime(**inputs())
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048) if mode == "bad_signature" else signing_key
    token = signed_token(key, **({"exp": 1} if mode == "expired" else {}))
    with TestClient(create_app(auth_runtime=runtime, auth_session_factory=setup.factory)) as client:
        check(client.get(PATH, headers={"Authorization": "Bearer " + token}), 200 if mode == "valid" else 401)
        if mode == "valid":
            check(client.get(PATH, headers={"Authorization": "Bearer " + token}), 200)
    assert len(seen) == 1
    assert len(setup.sessions) == (2 if mode == "valid" else 0)


@pytest.mark.parametrize("rows,status", [([], 403), ([fact(), fact()], 500)])
def test_missing_or_ambiguous_snapshot(setup, rows, status):
    setup.rows[:] = [dict(row, issuer=IDENTITY.issuer, subject=IDENTITY.subject) for row in rows]
    with TestClient(setup.app) as client:
        check(client.get(PATH + "?secret=x", headers=HEADERS), status)
    setup.sessions[0].close.assert_called_once()


def test_store_query_outage(setup, monkeypatch):
    monkeypatch.setattr(service, "get_current_user_rows", Mock(side_effect=RuntimeError("secret SQL")))
    with TestClient(setup.app) as client:
        check(client.get(PATH + "?secret=x", headers=HEADERS), 503)
    setup.sessions[0].rollback.assert_called_once()
    setup.sessions[0].close.assert_called_once()


def test_serialization_failure_sanitized(setup, monkeypatch):
    monkeypatch.setattr(CurrentUserRead, "model_dump", Mock(side_effect=RuntimeError("secret context")))
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    setup.sessions[0].close.assert_called_once()


@pytest.mark.parametrize("stage", ["verify", "resolve", "rollback", "close"])
def test_process_controls_preserved_with_cleanup(setup, monkeypatch, stage):
    failure = KeyboardInterrupt()
    if stage == "verify":
        setup.runtime.verify.side_effect = failure
    elif stage == "resolve":
        monkeypatch.setattr(auth, "resolve_current_user", Mock(side_effect=failure))
    original = setup.factory

    def factory():
        session = original()
        if stage in {"rollback", "close"}:
            getattr(session, stage).side_effect = failure
        return session

    with pytest.raises(KeyboardInterrupt) as caught:
        auth._resolve("synthetic-token", setup.runtime, factory)
    assert caught.value is failure
    if stage != "verify":
        setup.sessions[0].close.assert_called_once()
    else:
        assert not setup.sessions


def test_ascii_and_token_size_boundaries(setup):
    async def run():
        for value, status in [(b"Bearer bad\xff", 401), (b"Bearer token\x00", 401),
                              (b"Bearer " + b"x" * 16384, 200)]:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=setup.app),
                                         base_url="http://synthetic") as client:
                check(await client.get(PATH, headers=[(b"authorization", value)]), status)
    asyncio.run(run())


@pytest.mark.parametrize("state", ["transaction", "new", "dirty", "deleted",
                                   "connection", "unbound", "inspection"])
def test_invalid_borrowed_session_is_not_cleaned_up(setup, monkeypatch, state):
    from sqlalchemy.engine import Connection

    session = setup.factory()
    transaction = None
    if state == "transaction":
        transaction = session.begin()
    elif state in {"new", "dirty", "deleted"}:
        # Expose an inconsistent pending-state snapshot without opening a DB.
        monkeypatch.setattr(Session, state, property(lambda _: {object()}))
    elif state == "connection":
        session.bind = Mock(spec=Connection)
    elif state == "unbound":
        session.bind = None
    else:
        session.in_transaction = Mock(side_effect=RuntimeError("private inspection"))
    app = create_app(auth_runtime=setup.runtime, auth_session_factory=lambda: session)
    try:
        with TestClient(app) as client:
            check(client.request("GET", PATH + "?private=x",
                                 headers=HEADERS, content=b"private"), 500)
        session.rollback.assert_not_called()
        session.close.assert_not_called()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
        assert not any(name == "read" for name, _ in setup.events)
        if transaction is not None:
            assert session.in_transaction()
    finally:
        if transaction is not None:
            transaction.rollback()  # Only the test owner cleans up borrowed work.


def test_real_pending_object_survives_invalid_factory_return(setup):
    from app.models import Restaurant

    session = setup.factory()
    pending = Restaurant(name="Synthetic pending", currency="USD", timezone="UTC")
    session.add(pending)
    app = create_app(auth_runtime=setup.runtime, auth_session_factory=lambda: session)
    try:
        with TestClient(app) as client:
            check(client.get(PATH, headers=HEADERS), 500)
        assert pending in session.new and session.in_transaction()
        session.rollback.assert_not_called()
        session.close.assert_not_called()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
    finally:
        Session.rollback(session)  # Test-owned logical transaction; no DB access.


def test_non_session_factory_result_remains_untouched(setup):
    borrowed = SimpleNamespace(rollback=Mock(), close=Mock(), flush=Mock(), commit=Mock())
    app = create_app(auth_runtime=setup.runtime, auth_session_factory=lambda: borrowed)
    with TestClient(app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    for method in ("rollback", "close", "flush", "commit"):
        getattr(borrowed, method).assert_not_called()


def test_cleanup_failure_overrides_prepared_denial(setup):
    setup.rows[0] = dict(setup.rows[0], state="disabled")
    original = setup.factory

    def factory():
        session = original()
        session.rollback.side_effect = OSError("private cleanup failure")
        return session

    app = create_app(auth_runtime=setup.runtime, auth_session_factory=factory)
    with TestClient(app) as client:
        check(client.get(PATH, headers=HEADERS), 503)
    setup.sessions[0].close.assert_called_once()


def test_first_process_control_survives_multiple_cleanup_failures(setup):
    original = setup.factory
    first = KeyboardInterrupt("private signal")

    def factory():
        session = original()
        session.rollback.side_effect = first
        session.close.side_effect = SystemExit("private second signal")
        return session

    with pytest.raises(KeyboardInterrupt) as caught:
        auth._resolve("synthetic-token", setup.runtime, factory)
    assert caught.value is first
    setup.sessions[0].close.assert_called_once()


def test_inflight_process_control_survives_cleanup_signal(setup, monkeypatch):
    first = KeyboardInterrupt("private resolver signal")
    monkeypatch.setattr(auth, "resolve_current_user", Mock(side_effect=first))
    original = setup.factory

    def factory():
        session = original()
        session.rollback.side_effect = SystemExit("private cleanup signal")
        return session

    with pytest.raises(KeyboardInterrupt) as caught:
        auth._resolve("synthetic-token", setup.runtime, factory)
    assert caught.value is first
    setup.sessions[0].close.assert_called_once()


def test_worker_dispatch_failure_is_sanitized(setup, monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(auth, "run_in_threadpool", AsyncMock(
        side_effect=RuntimeError("private worker failure")))
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    setup.runtime.verify.assert_not_called()
    assert not setup.sessions


def test_cleanup_signal_is_not_swallowed_by_callers_handled_exception(setup):
    original = setup.factory
    failure = KeyboardInterrupt("private cleanup signal")

    def factory():
        session = original()
        session.rollback.side_effect = failure
        return session

    try:
        raise SystemExit("already handled caller signal")
    except SystemExit:
        with pytest.raises(KeyboardInterrupt) as caught:
            auth._resolve("synthetic-token", setup.runtime, factory)
    assert caught.value is failure
    setup.sessions[0].close.assert_called_once()
