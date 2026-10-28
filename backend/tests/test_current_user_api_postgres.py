"""CI-only signed HTTP + PostgreSQL context checks using synthetic identities.

This covers the account-context boundary, not public resource authorization,
provisioning, activation, live Cognito, or provider key fetching.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import os
import threading
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import (
    CognitoTokenPolicy, TrustedVerificationKey, verify_cognito_access_token,
)
from app.main import create_app
from app.models import Restaurant, User, UserIdentityLink
from test_current_user_postgres import (
    ISSUER, OTHER_ISSUER, database_snapshot, db as resolver_db,
    expected_context, record_sql,
)

PATH = "/api/v1/auth/me"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
CLIENT_ID = "synthetic-http-client"
KID = "synthetic-http-key"
ERRORS = {401: "Authentication required.", 403: "Access denied.",
          422: "Unsupported request input.", 500: "Unable to resolve account context."}


def validate_ci_destination(environ):
    """Validate raw equality and an exact destination without opening anything."""
    raw = environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw or environ.get("DATABASE_URL") != raw:
        raise ValueError("Invalid CI database configuration")
    try:
        url = make_url(raw)
        valid = (url.drivername == "postgresql+psycopg" and url.host == "127.0.0.1"
                 and url.port == 5432 and url.database == "restropilot_seed_test_ci"
                 and not url.query)
    except (ArgumentError, TypeError, ValueError):
        raise ValueError("Invalid CI database configuration") from None
    if not valid:
        raise ValueError("Invalid CI database configuration")


@pytest.fixture
def http_db(request):
    # No resolver_db argument: pytest must not activate it before this gate.
    if os.environ.get("GITHUB_ACTIONS") != "true":
        pytest.skip("CI-only")
    try:
        validate_ci_destination(os.environ)
    except ValueError:
        pytest.fail("Invalid CI database configuration", pytrace=False)
    return request.getfixturevalue("resolver_db")


@pytest.fixture(scope="module")
def signing_keys():
    return tuple(rsa.generate_private_key(public_exponent=65537, key_size=2048)
                 for _ in range(2))


class SyntheticRuntime:
    """Trusted test configuration pins policy; tokens cannot select an issuer."""

    def __init__(self, issuer, key, events):
        self.policy = CognitoTokenPolicy(
            issuer=issuer, interactive_client_ids=frozenset({CLIENT_ID}),
            audience_mode="ordinary", required_scopes=frozenset({"context.read"}))
        self.key = TrustedVerificationKey(key.public_key(), KID)
        self.events = events

    def public_key(self, issuer, kid):
        assert issuer == self.policy.issuer and kid == KID
        return self.key

    def verify(self, token):
        self.events.append(("verify", threading.get_ident()))
        return verify_cognito_access_token(
            token, self.policy, self.public_key, clock=lambda: NOW)


def signed_access(key, identity, *, expired=False):
    timestamp = int(NOW.timestamp())
    return jwt.encode({
        "iss": identity.issuer, "sub": identity.subject, "token_use": "access",
        "client_id": CLIENT_ID, "scope": "context.read", "iat": timestamp - 120,
        "exp": timestamp - 1 if expired else timestamp + 120,
    }, key, algorithm="RS256", headers={"kid": KID})


@contextmanager
def http_boundary(db, signing_keys, *, issuer=ISSUER):
    events, sessions = [], []

    class ObservedSession(Session):
        # Observe attempts while preserving all actual SQLAlchemy behavior.
        def rollback(self):
            events.append(("rollback", threading.get_ident()))
            return super().rollback()

        def close(self):
            events.append(("close", threading.get_ident()))
            return super().close()

        def commit(self):
            events.append(("commit", threading.get_ident()))
            return super().commit()

        def flush(self, *args, **kwargs):
            events.append(("flush", threading.get_ident()))
            return super().flush(*args, **kwargs)

        def execute(self, *args, **kwargs):
            events.append(("execute", threading.get_ident()))
            return super().execute(*args, **kwargs)

    def factory():
        events.append(("factory", threading.get_ident()))
        session = ObservedSession(db["engine"])
        assert not session.in_transaction()
        assert session.bind is db["engine"]
        sessions.append(session)
        return session

    runtime = SyntheticRuntime(issuer, signing_keys[0], events)
    app = create_app(auth_runtime=runtime, auth_session_factory=factory)
    try:
        with TestClient(app) as client:
            yield SimpleNamespace(db=db, client=client, events=events, sessions=sessions,
                                  keys=signing_keys)
    finally:
        # Also release sessions if an assertion or client failure interrupted a test.
        for session in sessions:
            Session.close(session)


def request_checked(boundary, token, status, *, query="", body=b"", verified=True):
    engine = boundary.db["engine"]
    before = database_snapshot(engine)
    assert engine.pool.checkedout() == 0
    old_sessions = len(boundary.sessions)
    old_events = len(boundary.events)
    headers = {} if token is None else {"Authorization": "Bearer " + token}
    with record_sql(engine) as statements:
        response = boundary.client.request("GET", PATH + query, headers=headers, content=body)
    new_sessions = boundary.sessions[old_sessions:]
    assert len(new_sessions) == int(verified)
    if verified:
        assert len(statements) == 1
        assert statements[0].lstrip().upper().startswith("SELECT ")
        # Validate the one statement is the actual identity/context lookup.
        assert all(table in statements[0] for table in ("user_identity_links", "users", "restaurants"))
        assert [name for name, _ in boundary.events[old_events:]] == [
            "verify", "factory", "execute", "rollback", "close"]
        assert len({thread for _, thread in boundary.events[old_events:]}) == 1
        assert boundary.events[old_events][1] != threading.get_ident()
    else:
        assert statements == []
        assert [name for name, _ in boundary.events[old_events:]] == ([] if token is None else ["verify"])
    # Check the lifetime before taking the after snapshot, which itself checks out.
    for session in new_sessions:
        assert not session.in_transaction()
        assert not session.new and not session.dirty and not session.deleted
        assert not session.identity_map
    assert engine.pool.checkedout() == 0
    assert database_snapshot(engine) == before
    assert engine.pool.checkedout() == 0
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert response.headers.get("www-authenticate") == ("Bearer" if status == 401 else None)
    if status != 200:
        assert response.json() == {"detail": ERRORS[status]}
    return response


@pytest.mark.parametrize("label,index,role,issuer", [
    ("owner", 0, "owner", ISSUER), ("manager", 0, "manager", ISSUER),
    ("staff", 1, "staff", OTHER_ISSUER),
])
def test_exact_signed_context(http_db, signing_keys, label, index, role, issuer):
    with http_boundary(http_db, signing_keys, issuer=issuer) as boundary:
        token = signed_access(signing_keys[0], http_db["identities"][label])
        assert request_checked(boundary, token, 200).json() == expected_context(http_db, label, index, role)


@pytest.mark.parametrize("mode", ["missing", "expired", "bad_signature", "wrong_issuer", "foreign_under_other_policy"])
def test_rejected_credentials_do_not_open_session(http_db, signing_keys, mode):
    issuer = OTHER_ISSUER if mode == "foreign_under_other_policy" else ISSUER
    identity = http_db["identities"]["staff" if mode == "wrong_issuer" else "owner"]
    key = signing_keys[1] if mode == "bad_signature" else signing_keys[0]
    token = None if mode == "missing" else signed_access(key, identity, expired=mode == "expired")
    with http_boundary(http_db, signing_keys, issuer=issuer) as boundary:
        request_checked(boundary, token, 401, query="?private=synthetic", body=b"synthetic", verified=False)


@pytest.mark.parametrize("label", ["unknown", "disabled", "inactive", "unsupported"])
def test_verified_account_denial_precedes_request_input(http_db, signing_keys, label):
    from app.core.cognito_token_verifier import VerifiedCognitoIdentity

    identity = (VerifiedCognitoIdentity(ISSUER, "SyntheticUnmapped") if label == "unknown"
                else http_db["identities"][label])
    with http_boundary(http_db, signing_keys) as boundary:
        request_checked(boundary, signed_access(signing_keys[0], identity), 403,
                        query="?role=owner", body=b"synthetic")


@pytest.mark.parametrize("query,body", [("?role=owner", b""), ("", b"synthetic")])
def test_valid_context_precedes_unsupported_input(http_db, signing_keys, query, body):
    with http_boundary(http_db, signing_keys) as boundary:
        request_checked(boundary, signed_access(signing_keys[0], http_db["identities"]["owner"]),
                        422, query=query, body=body)


def test_database_legal_corruption_returns_sanitized_500(http_db, signing_keys):
    with http_db["engine"].begin() as connection:
        connection.execute(update(Restaurant).where(Restaurant.id == http_db["restaurants"][0])
                           .values(currency="usd"))
    with http_boundary(http_db, signing_keys) as boundary:
        request_checked(boundary, signed_access(signing_keys[0], http_db["identities"]["owner"]), 500)


def test_same_app_rereads_role_membership_link_and_activity(http_db, signing_keys):
    token = signed_access(signing_keys[0], http_db["identities"]["owner"])
    with http_boundary(http_db, signing_keys) as boundary:
        assert request_checked(boundary, token, 200).json() == expected_context(http_db, "owner", 0, "owner")
        with http_db["engine"].begin() as connection:
            connection.execute(update(User).where(User.id == http_db["users"]["owner"])
                               .values(role="manager", restaurant_id=http_db["restaurants"][1]))
        assert request_checked(boundary, token, 200).json() == expected_context(http_db, "owner", 1, "manager")
        with http_db["engine"].begin() as connection:
            connection.execute(update(UserIdentityLink).where(UserIdentityLink.id == http_db["links"]["owner"])
                               .values(state="disabled"))
        request_checked(boundary, token, 403)
        with http_db["engine"].begin() as connection:
            connection.execute(update(User).where(User.id == http_db["users"]["manager"])
                               .values(is_active=False))
        request_checked(boundary, signed_access(signing_keys[0], http_db["identities"]["manager"]), 403)
        assert len({id(session) for session in boundary.sessions}) == 4


# Pure guard checks take explicit synthetic dictionaries; no DB fixture activation.
CI_URL = "postgresql+psycopg://synthetic:synthetic@127.0.0.1:5432/restropilot_seed_test_ci"


@pytest.mark.parametrize("raw", [None, "not-a-url", "sqlite://",
    CI_URL.replace("127.0.0.1", "localhost"), CI_URL.replace("127.0.0.1", "192.0.2.1"),
    CI_URL.replace(":5432", ":5433"), CI_URL.replace(":5432", ""),
    CI_URL.replace("_ci", "_other"), CI_URL + "?sslmode=disable",
    CI_URL.replace("postgresql+psycopg", "postgresql"), CI_URL.replace(":5432", ":invalid"),
])
def test_guard_rejects_invalid_destination_without_database(raw):
    with pytest.raises(ValueError, match="^Invalid CI database configuration$"):
        validate_ci_destination({"DATABASE_URL": raw, "RESTROPILOT_TEST_DATABASE_URL": raw})


def test_guard_requires_raw_url_equality_without_database():
    with pytest.raises(ValueError, match="^Invalid CI database configuration$"):
        validate_ci_destination({"DATABASE_URL": CI_URL.replace("synthetic:synthetic", "other:synthetic"),
                                 "RESTROPILOT_TEST_DATABASE_URL": CI_URL})
    validate_ci_destination({"DATABASE_URL": CI_URL, "RESTROPILOT_TEST_DATABASE_URL": CI_URL})


@pytest.mark.parametrize("ci", [None, "false", "TRUE"])
def test_guard_skips_before_fixture_activation_without_database(monkeypatch, ci):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    if ci is not None:
        monkeypatch.setenv("GITHUB_ACTIONS", ci)

    class Request:
        def getfixturevalue(self, name):
            pytest.fail("Resolver fixture must not be activated")

    with pytest.raises(pytest.skip.Exception, match="CI-only"):
        http_db.__wrapped__(Request())


@pytest.mark.parametrize("mode", ["missing", "mismatch", "wrong_host"])
def test_guard_fails_inside_ci_before_database_fixture(monkeypatch, mode):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("DATABASE_URL", CI_URL)
    monkeypatch.setenv("RESTROPILOT_TEST_DATABASE_URL", CI_URL)
    if mode == "missing":
        monkeypatch.delenv("RESTROPILOT_TEST_DATABASE_URL")
    elif mode == "mismatch":
        monkeypatch.setenv("DATABASE_URL", "sqlite://")
    else:
        wrong = CI_URL.replace("127.0.0.1", "192.0.2.1")
        monkeypatch.setenv("DATABASE_URL", wrong)
        monkeypatch.setenv("RESTROPILOT_TEST_DATABASE_URL", wrong)

    class Request:
        def getfixturevalue(self, name):
            raise AssertionError("Unsafe fixture activation")

    with pytest.raises(pytest.fail.Exception, match="^Invalid CI database configuration$"):
        http_db.__wrapped__(Request())
