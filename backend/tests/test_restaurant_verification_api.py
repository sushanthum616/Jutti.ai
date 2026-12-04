"""Applicant HTTP checks with fresh Session seams and no database connections."""
import asyncio
import json
import threading
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.api.auth as auth
import app.api.restaurant_verification as api
from app.core.cognito_token_verifier import (
    InvalidCredential, TokenPolicyInvalid, VerificationUnavailable, VerifiedCognitoIdentity,
)
from app.schemas.restaurant_verification import VerificationStatus, VerificationSubmissionReceipt
from app.services.restaurant_verification import RestaurantVerificationError
from test_current_user_api import no_network_or_database
from test_cognito_runtime import PROFILE

PATH = "/api/v1/onboarding/restaurant-verification"
HEADERS = {"Authorization": "Bearer synthetic-token"}
IDENTITY = VerifiedCognitoIdentity(PROFILE.issuer, "unlinked-subject")
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
COMMAND = UUID("5d3e41c2-2e00-4b37-9711-87cd21cd4d53")
REQUEST_ID = UUID("4faf97e8-49e0-4c07-bd17-bbf192ae8bcb")
BODY = dict(command_ref=str(COMMAND), restaurant_name="Claimed Cafe",
            restaurant_address="Claimed address", contact_name="Applicant",
            contact_email="applicant@example.test", relationship="Owner claim")


def application(runtime, factory):
    app = FastAPI()
    app.include_router(api.create_restaurant_verification_router(
        auth_runtime=runtime, auth_session_factory=factory))
    return app


def check(response, status):
    assert response.status_code == status, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers.get("www-authenticate") == ("Bearer" if status == 401 else None)
    if status >= 400:
        assert response.json() == {"detail": api._DETAILS[status]}


@pytest.fixture
def setup(monkeypatch):
    events, sessions = [], []
    engine = create_engine("sqlite://")  # Construction only; connections are forbidden.

    def factory():
        events.append(("factory", threading.get_ident()))
        session = Session(engine)
        session.rollback = Mock(side_effect=lambda: events.append(("rollback", threading.get_ident())))
        session.close = Mock(side_effect=lambda: events.append(("close", threading.get_ident())))
        session.commit = Mock(side_effect=AssertionError("Only trusted services commit"))
        session.flush = Mock(side_effect=AssertionError("Only trusted services flush"))
        sessions.append(session)
        return session

    def verify(token):
        events.append(("verify", threading.get_ident()))
        return IDENTITY

    receipt = dict(request_id=REQUEST_ID, command_ref=COMMAND, submitted_at=NOW,
                   status_at_submission="pending_review")
    status = dict(request_id=REQUEST_ID, restaurant_name=BODY["restaurant_name"],
                  restaurant_address=BODY["restaurant_address"], state="pending_review",
                  version=1, submitted_at=NOW, reviewed_at=None)

    def submit(session, identity, request):
        events.append(("submit", threading.get_ident()))
        assert identity is IDENTITY and request.command_ref == COMMAND
        return receipt

    def read(session, identity):
        events.append(("read", threading.get_ident()))
        assert identity is IDENTITY
        return status

    monkeypatch.setattr(api, "submit_verification_request", Mock(side_effect=submit))
    monkeypatch.setattr(api, "get_own_verification_status", Mock(side_effect=read))
    monkeypatch.setattr(auth, "resolve_current_user", Mock(side_effect=AssertionError("No membership lookup")))
    monkeypatch.setattr(auth, "run_context_read", Mock(side_effect=AssertionError("No context boundary")))
    runtime = SimpleNamespace(verify=Mock(side_effect=verify))
    return SimpleNamespace(app=application(runtime, factory), runtime=runtime, factory=factory,
                           engine=engine, events=events, sessions=sessions,
                           receipt=receipt, status=status)


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic secret"},
    {"Authorization": "Bearer  token"}, {"Authorization": "Bearer " + "x" * 16385},
    [("Authorization", "Bearer a"), ("authorization", "Bearer b")]])
def test_invalid_bearer_precedes_input_and_factory(setup, method, headers):
    with TestClient(setup.app) as client:
        check(client.request(method, PATH + "?role=owner", headers=headers, content=b"x" * 9000), 401)
    assert not setup.events


@pytest.mark.parametrize("failure,status", [(InvalidCredential(), 401),
    (VerificationUnavailable(), 503), (TokenPolicyInvalid(), 503), (ValueError("secret"), 500)])
def test_verification_errors_precede_input(setup, failure, status):
    setup.runtime.verify.side_effect = failure
    with TestClient(setup.app) as client:
        check(client.post(PATH + "?role=owner", headers=HEADERS, content=b"x" * 9000), status)
    assert not setup.sessions


@pytest.mark.parametrize("identity", [None, SimpleNamespace(issuer=IDENTITY.issuer, subject="x"),
    VerifiedCognitoIdentity(" ", "x"), VerifiedCognitoIdentity(IDENTITY.issuer, "bad subject"),
    VerifiedCognitoIdentity(IDENTITY.issuer, "x" * 129),
    VerifiedCognitoIdentity(IDENTITY.issuer, "bad" + chr(0))])
def test_invalid_trusted_identity_fails_closed(setup, identity):
    setup.runtime.verify.side_effect = None
    setup.runtime.verify.return_value = identity
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    assert not setup.sessions


def test_submission_and_own_fresh_status_without_membership(setup):
    with TestClient(setup.app) as client:
        receipt = client.post(PATH, headers=HEADERS, json=BODY)
        check(receipt, 201)
        assert set(receipt.json()) == {"request_id", "command_ref", "submitted_at", "status_at_submission"}
        first = client.request("GET", PATH, headers=HEADERS, content=b"ignored body")
        check(first, 200)
        assert first.json()["state"] == "pending_review"
        setup.status.update(state="verified_pending_provisioning", version=2, reviewed_at=NOW)
        second = client.get(PATH, headers=HEADERS)
        check(second, 200)
        assert second.json()["state"] == "verified_pending_provisioning"
        assert set(second.json()) == {"request_id", "restaurant_name", "restaurant_address", "state",
                                       "version", "submitted_at", "reviewed_at"}
    assert len({id(session) for session in setup.sessions}) == 3
    assert [event for event, _ in setup.events] == [
        "verify", "factory", "submit", "rollback", "close",
        "verify", "factory", "read", "rollback", "close",
        "verify", "factory", "read", "rollback", "close"]
    for session in setup.sessions:
        session.commit.assert_not_called()
        session.flush.assert_not_called()
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
    auth.resolve_current_user.assert_not_called()
    auth.run_context_read.assert_not_called()


def test_replay_keeps_original_receipt_after_review_and_changed_claim_conflicts(setup, monkeypatch):
    original_submit = api.submit_verification_request.side_effect

    def submit(session, identity, request):
        if request.restaurant_name != BODY["restaurant_name"]:
            raise RestaurantVerificationError("request_conflict")
        return original_submit(session, identity, request)

    monkeypatch.setattr(api, "submit_verification_request", submit)
    with TestClient(setup.app) as client:
        original = client.post(PATH, headers=HEADERS, json=BODY)
        setup.status.update(state="rejected", version=2, reviewed_at=NOW)
        replay = client.post(PATH, headers=HEADERS, json=BODY)
        check(replay, 201)
        assert replay.json() == original.json()
        check(client.post(PATH, headers=HEADERS, json=BODY | {"restaurant_name": "Changed"}), 409)


@pytest.mark.parametrize("query", ["?role=owner", "?unknown=1&unknown=2", "?command_ref=x"])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_unsupported_query_before_factory(setup, query, method):
    with TestClient(setup.app) as client:
        check(client.request(method, PATH + query, headers=HEADERS, json=BODY), 422)
    assert [event for event, _ in setup.events] == ["verify"]


@pytest.mark.parametrize("body", [b"", b"null", b"[]", b"true", b"{broken", b"NaN",
    b'{"command_ref":"a","command_ref":"b"}', b'{"unknown":NaN}', b'"text"', b"\xff"])
def test_invalid_json_before_factory(setup, body):
    with TestClient(setup.app) as client:
        check(client.post(PATH, headers=HEADERS | {"Content-Type": "application/json"}, content=body), 422)
    assert not setup.sessions


@pytest.mark.parametrize("field", ["role", "subject", "issuer", "restaurant_id", "approved",
    "business_evidence_ref", "authority_evidence_ref", "state", "version", "request_id"])
def test_claims_cannot_set_authority_or_private_evidence(setup, field):
    with TestClient(setup.app) as client:
        check(client.post(PATH, headers=HEADERS, json=BODY | {field: "secret"}), 422)
    assert not setup.sessions


def test_stream_limit_auth_before_read_and_no_content_length_trust(setup):
    async def exercise():
        reads = []

        async def chunks():
            reads.append("read")
            assert setup.events[0][0] == "verify"
            yield b" " * 4096
            yield b" " * 4096
            yield b"x"

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=setup.app), base_url="http://test") as client:
            result = await client.post(PATH, headers=HEADERS | {"Content-Length": "1", "Content-Type": "application/json"}, content=chunks())
            check(result, 413)
        assert reads == ["read"]

    asyncio.run(exercise())
    assert not setup.sessions


def test_missing_and_service_errors(setup, monkeypatch):
    api.get_own_verification_status.side_effect = None
    api.get_own_verification_status.return_value = None
    with TestClient(setup.app) as client:
        check(client.get(PATH, headers=HEADERS), 404)
        for code, status in [("request_conflict", 409), ("commit_outcome_unknown", 503),
                             ("verification_unavailable", 503), ("private-sql-secret", 500)]:
            monkeypatch.setattr(api, "submit_verification_request", Mock(side_effect=RestaurantVerificationError(code)))
            check(client.post(PATH, headers=HEADERS, json=BODY), status)
        monkeypatch.setattr(api, "get_own_verification_status", Mock(side_effect=RuntimeError("SQL secret")))
        check(client.get(PATH, headers=HEADERS), 500)
    for session in setup.sessions:
        session.rollback.assert_called_once()
        session.close.assert_called_once()


@pytest.mark.parametrize("kind", ["receipt", "status"])
def test_constructed_invalid_service_output_revalidated(setup, kind):
    if kind == "receipt":
        api.submit_verification_request.side_effect = None
        api.submit_verification_request.return_value = VerificationSubmissionReceipt.model_construct(
            **(setup.receipt | {"command_ref": uuid4()}))
    else:
        api.get_own_verification_status.side_effect = None
        api.get_own_verification_status.return_value = VerificationStatus.model_construct(
            **(setup.status | {"state": "verified_pending_provisioning"}))
    with TestClient(setup.app) as client:
        check(client.request("POST" if kind == "receipt" else "GET", PATH, headers=HEADERS, json=BODY), 500)


@pytest.mark.parametrize("result", [None, object(), "not a session"])
def test_bad_factory_result_untouched(setup, result):
    with TestClient(application(setup.runtime, lambda: result)) as client:
        check(client.get(PATH, headers=HEADERS), 500)


def test_dirty_or_nonconventional_borrowed_session_not_cleaned(setup):
    from app.models.restaurant_verification import RestaurantVerificationRequestRecord
    dirty = Session(setup.engine)
    dirty.add(RestaurantVerificationRequestRecord())
    overridden = Session(setup.engine)
    overridden.get_bind = Mock(return_value=setup.engine)
    for candidate in [dirty, overridden, Session()]:
        candidate.rollback = Mock()
        candidate.close = Mock()
        with TestClient(application(setup.runtime, lambda: candidate)) as client:
            check(client.get(PATH, headers=HEADERS), 500)
        candidate.rollback.assert_not_called()
        candidate.close.assert_not_called()


@pytest.mark.parametrize("method", ["rollback", "close"])
def test_owned_cleanup_failure_unavailable_and_both_attempted(setup, method):
    def factory():
        candidate = setup.factory()
        getattr(candidate, method).side_effect = RuntimeError("private cleanup error")
        return candidate

    with TestClient(application(setup.runtime, factory)) as client:
        check(client.post(PATH, headers=HEADERS, json=BODY), 503)
    setup.sessions[0].rollback.assert_called_once()
    setup.sessions[0].close.assert_called_once()


def test_missing_runtime_or_factory():
    for runtime, factory in [(None, Mock()), (SimpleNamespace(verify=lambda token: IDENTITY), None)]:
        with TestClient(application(runtime, factory)) as client:
            check(client.get(PATH), 401)
            check(client.get(PATH, headers=HEADERS), 503)


def test_schema_exposes_only_two_applicant_operations(setup):
    paths = setup.app.openapi()["paths"]
    assert set(paths) == {PATH}
    assert set(paths[PATH]) == {"get", "post"}
    assert paths[PATH]["post"]["requestBody"]["required"] is True
    assert "requestBody" not in paths[PATH]["get"]
    assert set(paths[PATH]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]) == set(BODY)


def test_exact_body_cap_and_duplicate_valid_claim_keys(setup):
    body = json.dumps(BODY).encode()
    assert len(body) < 8192
    repeated = body[:-1] + b',"restaurant_name":"Repeated"}'
    with TestClient(setup.app) as client:
        check(client.post(PATH, headers=HEADERS | {"Content-Type": "application/json"}, content=body + b" " * (8192 - len(body))), 201)
        check(client.post(PATH, headers=HEADERS | {"Content-Type": "application/json"}, content=repeated), 422)
    assert len(setup.sessions) == 1


@pytest.mark.parametrize("model_name", ["RestaurantVerificationRequestRecord", "RestaurantVerificationReview"])
@pytest.mark.parametrize("binding", ["mapper", "table"])
def test_nondefault_model_bindings_reject_without_cleaning_borrowed_session(setup, model_name, binding):
    model = getattr(api, model_name)
    alternate = create_engine("sqlite://")
    key = model if binding == "mapper" else model.__table__
    candidate = Session(setup.engine, binds={key: alternate})
    candidate.rollback = Mock()
    candidate.close = Mock()
    with TestClient(application(setup.runtime, lambda: candidate)) as client:
        check(client.get(PATH, headers=HEADERS), 500)
    candidate.rollback.assert_not_called()
    candidate.close.assert_not_called()


def test_real_rs256_concurrent_applicants_remain_isolated(setup, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    from app.core.cognito_runtime import build_cognito_runtime
    from test_cognito_runtime import inputs, install_transport, signed_token

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    install_transport(monkeypatch, key)
    runtime = build_cognito_runtime(**inputs())
    applicants = ["first-unlinked-applicant", "second-unlinked-applicant"]
    tokens = [signed_token(key, sub=subject) for subject in applicants]
    request_ids = {subject: uuid4() for subject in applicants}
    ownership = {}
    worker_threads = []
    barrier = threading.Barrier(2)

    def submit(session, identity, request):
        assert type(identity) is VerifiedCognitoIdentity
        assert identity.issuer == PROFILE.issuer
        assert identity.subject in applicants
        ownership[id(session)] = identity.subject
        worker_threads.append(threading.get_ident())
        barrier.wait(timeout=5)
        return dict(request_id=request_ids[identity.subject], command_ref=request.command_ref,
                    submitted_at=NOW, status_at_submission="pending_review")

    def read(session, identity):
        ownership[id(session)] = identity.subject
        return setup.status | {"request_id": request_ids[identity.subject],
                               "restaurant_name": identity.subject}

    monkeypatch.setattr(api, "submit_verification_request", submit)
    monkeypatch.setattr(api, "get_own_verification_status", read)
    app = application(runtime, setup.factory)

    async def exercise():
        loop_thread = threading.get_ident()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://synthetic") as client:
            submitted = await asyncio.gather(*[
                client.post(PATH, headers={"Authorization": "Bearer " + token}, json=BODY)
                for token in tokens])
            for subject, response in zip(applicants, submitted):
                check(response, 201)
                assert response.json()["request_id"] == str(request_ids[subject])
            statuses = await asyncio.gather(*[
                client.get(PATH, headers={"Authorization": "Bearer " + token}) for token in tokens])
            for subject, response in zip(applicants, statuses):
                check(response, 200)
                assert response.json()["request_id"] == str(request_ids[subject])
                assert response.json()["restaurant_name"] == subject
        assert loop_thread not in worker_threads

    asyncio.run(exercise())
    assert len(setup.sessions) == len(ownership) == 4
    assert set(ownership.values()) == set(applicants)
    for session in setup.sessions:
        session.rollback.assert_called_once()
        session.close.assert_called_once()
    auth.resolve_current_user.assert_not_called()


@pytest.mark.parametrize("media_type", [None, "text/plain", "application/octet-stream",
                                       "application/problem+json"])
def test_json_media_type_required_after_auth_before_session(setup, media_type):
    headers = dict(HEADERS)
    if media_type is not None:
        headers["Content-Type"] = media_type
    with TestClient(setup.app) as client:
        check(client.post(PATH, headers=headers, content=json.dumps(BODY)), 422)
        headers["Authorization"] = "Basic invalid"
        check(client.post(PATH, headers=headers, content=json.dumps(BODY)), 401)
    assert [event for event, _ in setup.events] == ["verify"]
    assert not setup.sessions


def test_json_charset_media_type_accepted(setup):
    with TestClient(setup.app) as client:
        check(client.post(PATH, headers=HEADERS | {"Content-Type": "application/json; charset=utf-8"},
                          content=json.dumps(BODY)), 201)
