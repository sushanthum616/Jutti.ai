"""CI-only PostgreSQL verification bridge, signed access and lifecycle recovery.

Uses an empty migrated loopback scratch database through existing guarded
fixtures. This module never creates/migrates a database or contacts Cognito.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.main import create_app
from app.models import User, UserIdentityEvent, UserIdentityLink
from app.models.restaurant_verification import RestaurantVerificationRequestRecord, RestaurantVerificationReview
from app.schemas.user_identity import UserIdentityCreateRequest, UserIdentityActivateRequest
from app.services import restaurant_verification as verification
from app.services import user_identity_provisioning as lifecycle
from app.services import verified_restaurant_onboarding as bridge
from test_current_user_api_postgres import (
    ISSUER, SyntheticRuntime, signed_access, signing_keys, validate_ci_destination,
)
from test_current_user_postgres import database_snapshot, db as resolver_db
from test_restaurant_verification_postgres import verification_db
from test_restaurant_verification_service import submission, review

IDENTITY = VerifiedCognitoIdentity(ISSUER, "SyntheticBridgeApplicant")
PATH = "/api/v1/onboarding/restaurant-verification"
EXCLUDED_TABLES = {"restaurant_verification_requests", "restaurant_verification_reviews",
                   "user_identity_links", "user_identity_events"}


def operational_snapshot(db):
    rows, sequences = database_snapshot(db["engine"])
    return ({name: values for name, values in rows.items() if name not in EXCLUDED_TABLES},
            {key: value for key, value in sequences.items()
             if not key[1].startswith(("restaurant_verification_", "user_identity_"))})


@pytest.fixture
def onboarding_db(request):
    # Resolve the DB fixture only after the exact isolated CI destination gate.
    if os.environ.get("GITHUB_ACTIONS") != "true":
        pytest.skip("CI-only verified restaurant onboarding PostgreSQL checks.")
    try:
        validate_ci_destination(os.environ)
    except ValueError:
        pytest.fail("Invalid CI database configuration", pytrace=False)
    db = dict(request.getfixturevalue("verification_db"))
    db.update(role=getattr(request, "param", "manager"), create_command=uuid4(),
              activate_command=uuid4(), policy_calls=[], allow_policy=True)
    user_id = None
    try:
        with db["engine"].begin() as connection:
            user_id = connection.scalar(insert(User).values(
                restaurant_id=db["restaurants"][0], name="Synthetic onboarding applicant",
                email="synthetic-onboarding@example.test", role=db["role"], is_active=True,
            ).returning(User.id))
        db["user_id"] = user_id
        db["baseline"] = operational_snapshot(db)
        yield db
    finally:
        if user_id is not None:
            # Remove new durable evidence before its link/User, then let the
            # verification fixture clear review/request and resolver assert empty.
            with db["engine"].begin() as connection:
                connection.execute(delete(UserIdentityEvent).where(UserIdentityEvent.user_id == user_id))
                connection.execute(delete(UserIdentityLink).where(UserIdentityLink.user_id == user_id))
                connection.execute(delete(User).where(User.id == user_id))


def run(db, action, *args, session_type=Session, **kwargs):
    with session_type(db["engine"]) as session:
        return action(session, *args, **kwargs)


def prepared(db, *, decision="verified_pending_provisioning", receipt=None):
    receipt = receipt or run(db, verification.submit_verification_request,
                            IDENTITY, submission(command_ref=uuid4()))
    command = review(command_ref=uuid4(), request_id=receipt.request_id, decision=decision)
    def reviewer(intended, snapshot):
        assert intended == command and snapshot.subject == IDENTITY.subject
        assert snapshot.issuer == IDENTITY.issuer and snapshot.id == receipt.request_id
        return "synthetic-independent-reviewer"
    run(db, verification.review_verification_request, command, authorize=reviewer)
    return approval_from_store(db, receipt.request_id)


def approval_from_store(db, request_id):
    with db["engine"].connect() as connection:
        stored = connection.execute(select(RestaurantVerificationRequestRecord.__table__).where(
            RestaurantVerificationRequestRecord.id == request_id)).mappings().one()
        evidence = connection.execute(select(RestaurantVerificationReview.__table__).where(
            RestaurantVerificationReview.request_id == request_id)).mappings().one()
    return bridge.VerifiedRestaurantApproval(request_id=request_id, review_id=evidence["id"],
        issuer=stored["issuer"], subject=stored["subject"],
        submission_fingerprint=stored["submission_fingerprint"], review_fingerprint=evidence["review_fingerprint"],
        user_id=db["user_id"], restaurant_id=db["restaurants"][0], role=db["role"], is_active=True)


def policy(db, approval, request_type, command_ref, reason):
    # These expected facts represent independently trusted synthetic policy;
    # request fields and the approval audit string alone establish no authority.
    def authorize(intended, target, snapshot, evidence):
        db["policy_calls"].append((type(intended), intended.command_ref))
        if not db["allow_policy"]:
            raise PermissionError("Synthetic administrative policy revoked")
        assert type(intended) is request_type
        assert intended.command_ref == command_ref and intended.reason == reason
        assert intended.issuer == IDENTITY.issuer and intended.subject == IDENTITY.subject
        assert intended.user_id == db["user_id"]
        assert intended.approval_ref == bridge.approval_reference(approval)
        assert target.user_id == db["user_id"] and target.restaurant_id == db["restaurants"][0]
        assert target.role == db["role"] and target.is_active is True
        assert snapshot.id == approval.request_id and snapshot.version == 2
        assert snapshot.state == "verified_pending_provisioning"
        assert evidence.review_id == approval.review_id and evidence.request_id == snapshot.id
        assert evidence.decision == "verified_pending_provisioning"
        return "synthetic-independent-onboarding-operator"
    return authorize


def create(db, approval, *, command_ref=None, session_type=Session):
    command_ref = command_ref or db["create_command"]
    reason = "Independently approved restaurant identity create"
    return run(db, bridge.create_verified_identity, approval, command_ref=command_ref,
               reason=reason, authorize=policy(db, approval, UserIdentityCreateRequest, command_ref, reason),
               session_type=session_type)


def activate(db, approval, created, *, command_ref=None, session_type=Session):
    command_ref = command_ref or db["activate_command"]
    reason = "Explicitly approved first restaurant identity activation"
    return run(db, bridge.activate_verified_identity, approval, command_ref=command_ref,
               create_command_ref=db["create_command"], create_event_id=created.receipt.event_id,
               link_id=created.current.link_id, reason=reason,
               authorize=policy(db, approval, UserIdentityActivateRequest, command_ref, reason),
               session_type=session_type)


def identity_rows(db):
    with db["engine"].connect() as connection:
        return tuple(list(connection.execute(select(model.__table__).where(
            model.user_id == db["user_id"]).order_by(model.id)).mappings())
            for model in (UserIdentityLink, UserIdentityEvent))


def reject(action, code="identity_operator_not_authorized"):
    with pytest.raises(lifecycle.UserIdentityProvisioningError) as caught:
        action()
    assert caught.value.code == code and str(caught.value) == code
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("onboarding_db", ["owner", "manager"], indirect=True)
def test_signed_full_application_review_disabled_create_then_explicit_activation(onboarding_db, signing_keys):
    db = onboarding_db
    app = create_app(auth_runtime=SyntheticRuntime(ISSUER, signing_keys[0], []),
                     auth_session_factory=lambda: Session(db["engine"]))
    headers = {"Authorization": "Bearer " + signed_access(signing_keys[0], IDENTITY)}
    own = f'/api/v1/restaurants/{db["restaurants"][0]}/orders/saved'
    foreign = f'/api/v1/restaurants/{db["restaurants"][1]}/orders/saved'
    with TestClient(app) as client:
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 403
        assert client.get(own, headers=headers).status_code == 403
        response = client.post(PATH, headers=headers, json=submission(command_ref=uuid4()).model_dump(mode="json"))
        assert response.status_code == 201
        from app.schemas.restaurant_verification import VerificationSubmissionReceipt
        receipt = VerificationSubmissionReceipt.model_validate_json(response.content)
        approval = prepared(db, receipt=receipt)
        status = client.get(PATH, headers=headers)
        assert status.status_code == 200 and status.json()["state"] == "verified_pending_provisioning"
        assert not {"reviewer_ref", "business_evidence_ref", "authority_evidence_ref", "restaurant_id", "role"}.intersection(status.json())
        created = create(db, approval)
        assert created.current.state == "disabled" and created.current.lifecycle_version == 1
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 403
        assert client.get(own, headers=headers).status_code == 403
        activated = activate(db, approval, created)
        assert activated.current.state == "active" and activated.current.lifecycle_version == 2
        context = client.get("/api/v1/auth/me", headers=headers)
        assert context.status_code == 200
        assert context.json()["user"]["id"] == db["user_id"] and context.json()["user"]["role"] == db["role"]
        assert context.json()["restaurant"]["id"] == db["restaurants"][0]
        saved = client.get(own, headers=headers)
        assert saved.status_code == 200 and saved.json()["restaurant_id"] == db["restaurants"][0]
        assert saved.json()["orders"] == []
        assert client.get(foreign, headers=headers).status_code == 403
    links, events = identity_rows(db)
    assert len(links) == 1 and [event["action"] for event in events] == ["create", "activate"]
    assert all(event["approval_ref"] == bridge.approval_reference(approval) for event in events)
    assert operational_snapshot(db) == db["baseline"]
    assert db["engine"].pool.checkedout() == 0


@pytest.mark.parametrize("failure", ["unreviewed", "rejected", "wrong_review", "wrong_target", "changed_fingerprint", "stored_review_tampered"])
def test_unapproved_or_wrong_exact_evidence_cannot_create(onboarding_db, failure):
    db = onboarding_db
    if failure == "unreviewed":
        receipt = run(db, verification.submit_verification_request, IDENTITY, submission(command_ref=uuid4()))
        with db["engine"].connect() as connection:
            digest = connection.scalar(select(RestaurantVerificationRequestRecord.submission_fingerprint).where(
                RestaurantVerificationRequestRecord.id == receipt.request_id))
        approval = bridge.VerifiedRestaurantApproval(request_id=receipt.request_id, review_id=1,
            issuer=IDENTITY.issuer, subject=IDENTITY.subject, submission_fingerprint=digest,
            review_fingerprint="a" * 64, user_id=db["user_id"], restaurant_id=db["restaurants"][0],
            role=db["role"], is_active=True)
    else:
        approval = prepared(db, decision="rejected" if failure == "rejected" else "verified_pending_provisioning")
        if failure == "wrong_review": approval = replace(approval, review_id=approval.review_id + 1)
        elif failure == "wrong_target": approval = replace(approval, restaurant_id=db["restaurants"][1])
        elif failure == "changed_fingerprint": approval = replace(approval, review_fingerprint="f" * 64)
        elif failure == "stored_review_tampered":
            with db["engine"].begin() as connection:
                connection.execute(update(RestaurantVerificationReview).where(
                    RestaurantVerificationReview.id == approval.review_id).values(review_fingerprint="f" * 64))
    reject(lambda: create(db, approval))
    assert identity_rows(db) == ([], [])
    assert operational_snapshot(db) == db["baseline"]


@pytest.mark.parametrize("matching", [False, True])
def test_preexisting_disabled_links_from_another_grant_cannot_be_adopted(onboarding_db, matching):
    db = onboarding_db; approval = prepared(db)
    request = UserIdentityCreateRequest(command_ref=uuid4(), user_id=db["user_id"],
        issuer=IDENTITY.issuer, subject=IDENTITY.subject if matching else "AnotherGrantedIdentity",
        approval_ref="unrelated-synthetic-grant", reason="Separate synthetic administrative grant")
    run(db, lifecycle.create_user_identity_link, request, authorize=lambda intended, target: "other-trusted-operator")
    before = identity_rows(db)
    reject(lambda: create(db, approval))
    assert identity_rows(db) == before and before[0][0]["state"] == "disabled"
    assert operational_snapshot(db) == db["baseline"]


def test_original_create_and_activate_recovery_reauthorize_every_time(onboarding_db):
    db = onboarding_db; approval = prepared(db)
    created = create(db, approval)
    assert create(db, approval) == created
    activated = activate(db, approval, created)
    assert activate(db, approval, created) == activated
    assert len(db["policy_calls"]) == 4
    before = identity_rows(db)
    db["allow_policy"] = False
    reject(lambda: create(db, approval))
    reject(lambda: activate(db, approval, created))
    assert len(db["policy_calls"]) == 6 and identity_rows(db) == before
    assert operational_snapshot(db) == db["baseline"]


@pytest.mark.parametrize("action", ["create", "activate"])
def test_concurrent_distinct_commands_have_one_applied_transition(onboarding_db, action):
    db = onboarding_db; approval = prepared(db)
    created = create(db, approval) if action == "activate" else None
    barrier = Barrier(2)
    def attempt(index):
        barrier.wait(timeout=8)
        try:
            if action == "create": return create(db, approval, command_ref=uuid4())
            return activate(db, approval, created, command_ref=uuid4())
        except lifecycle.UserIdentityProvisioningError as error:
            return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    successes = [value for value in results if not isinstance(value, str)]
    failures = [value for value in results if isinstance(value, str)]
    assert len(successes) == len(failures) == 1
    assert successes[0].receipt.outcome == "applied"
    assert failures == ["identity_operator_not_authorized" if action == "create" else "identity_version_conflict"]
    links, events = identity_rows(db)
    assert len(links) == 1 and len(events) == (1 if action == "create" else 2)
    assert operational_snapshot(db) == db["baseline"]


@pytest.mark.parametrize("action", ["create", "activate"])
def test_failed_audit_insert_rolls_back_link_transition(onboarding_db, monkeypatch, action):
    db = onboarding_db; approval = prepared(db)
    created = create(db, approval) if action == "activate" else None
    before = identity_rows(db)
    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic private audit failure")
    with monkeypatch.context() as patch:
        patch.setattr(lifecycle, "insert_identity_event", fail)
        reject(lambda: create(db, approval) if action == "create" else activate(db, approval, created),
               "identity_database_error")
    assert identity_rows(db) == before
    assert operational_snapshot(db) == db["baseline"]


@pytest.mark.parametrize("action", ["create", "activate"])
def test_lost_commit_confirmation_recovers_original_durable_evidence(onboarding_db, action):
    db = onboarding_db; approval = prepared(db)
    created = create(db, approval) if action == "activate" else None
    class LostConfirmation(Session):
        def commit(self):
            super().commit()
            raise RuntimeError("Synthetic lost confirmation after real commit")
    reject(lambda: create(db, approval, session_type=LostConfirmation) if action == "create"
           else activate(db, approval, created, session_type=LostConfirmation), "identity_commit_outcome_unknown")
    before = identity_rows(db)
    recovered = create(db, approval) if action == "create" else activate(db, approval, created)
    assert recovered.receipt.outcome == "applied" and identity_rows(db) == before
    assert operational_snapshot(db) == db["baseline"]


def test_old_activation_retry_reports_later_disabled_state_without_reactivation(onboarding_db, signing_keys):
    db = onboarding_db; approval = prepared(db)
    created = create(db, approval); activated = activate(db, approval, created)
    with db["engine"].begin() as connection:
        connection.execute(update(UserIdentityLink).where(UserIdentityLink.id == created.current.link_id).values(
            state="disabled", lifecycle_version=3, updated_at=func.clock_timestamp()))
        connection.execute(insert(UserIdentityEvent).values(link_id=created.current.link_id,
            user_id=db["user_id"], issuer=IDENTITY.issuer, subject=IDENTITY.subject, command_ref=uuid4(),
            action="disable", outcome="applied", expected_version=2, previous_version=2,
            previous_state="active", resulting_version=3, resulting_state="disabled",
            previous_user_is_active=True, resulting_user_is_active=True,
            operator_ref="synthetic-fixture-lifecycle-operator", approval_ref="synthetic-later-disable",
            reason="Fixture models independent later administrative disable", request_fingerprint="d" * 64))
    before = identity_rows(db)
    recovered = activate(db, approval, created)
    assert recovered.receipt == activated.receipt
    assert recovered.current.state == "disabled" and recovered.current.lifecycle_version == 3
    assert identity_rows(db) == before
    reject(lambda: activate(db, approval, created, command_ref=uuid4()), "identity_version_conflict")
    app = create_app(auth_runtime=SyntheticRuntime(ISSUER, signing_keys[0], []),
                     auth_session_factory=lambda: Session(db["engine"]))
    with TestClient(app) as client:
        assert client.get("/api/v1/auth/me", headers={
            "Authorization": "Bearer " + signed_access(signing_keys[0], IDENTITY)}).status_code == 403
    assert identity_rows(db) == before
    assert operational_snapshot(db) == db["baseline"]



def test_inspector_pending_then_reviewed_create_returns_exact_observations_without_mutation(onboarding_db, monkeypatch):
    import json
    from sqlalchemy import text
    import app.verified_restaurant_onboarding_inspect as inspector

    db = onboarding_db
    submitted = run(db, verification.submit_verification_request, IDENTITY, submission(command_ref=uuid4()))
    original_collect = inspector._collect
    transactions = []

    def observe_transaction(session, request_id, user_id):
        transactions.append((session.scalar(text("SHOW transaction_isolation")),
                             session.scalar(text("SHOW transaction_read_only"))))
        return original_collect(session, request_id, user_id)

    monkeypatch.setattr(inspector, "_collect", observe_transaction)
    before = database_snapshot(db["engine"])
    with Session(db["engine"]) as session:
        pending = inspector.inspect_records(session, request_id=submitted.request_id, user_id=db["user_id"])
        assert not session.in_transaction()
    assert database_snapshot(db["engine"]) == before
    assert pending["observations_only"] is True
    assert pending["request"]["id"] == str(submitted.request_id)
    assert pending["request"]["state"] == "pending_review" and pending["request"]["version"] == 1
    assert pending["review"] is None and pending["create_event_anchors"] == []
    assert pending["identity_links"] == pending["identity_events"] == []
    assert pending["user"]["id"] == db["user_id"]
    assert pending["restaurant"]["id"] == db["restaurants"][0]
    assert pending["request"]["contact_email"] == submission().contact_email
    json.dumps(pending, allow_nan=False)  # No UUID/datetime encoder required.

    approval = prepared(db, receipt=submitted)
    created = create(db, approval)
    before = database_snapshot(db["engine"])
    with Session(db["engine"]) as session:
        observed = inspector.inspect_records(session, request_id=submitted.request_id, user_id=db["user_id"])
        assert not session.in_transaction()
    assert database_snapshot(db["engine"]) == before
    assert transactions == [("repeatable read", "on"), ("repeatable read", "on")]
    assert observed["observations_only"] is True and observed["version"] == 1
    assert observed["request"]["state"] == "verified_pending_provisioning"
    assert observed["request"]["submission_fingerprint"] == approval.submission_fingerprint
    assert (observed["request"]["issuer"], observed["request"]["subject"]) == (IDENTITY.issuer, IDENTITY.subject)
    assert observed["review"]["review_id"] == approval.review_id
    assert observed["review"]["review_fingerprint"] == approval.review_fingerprint
    assert observed["review"]["decision"] == "verified_pending_provisioning"
    assert observed["user"]["role"] == db["role"] and observed["user"]["is_active"] is True
    assert observed["user"]["restaurant_id"] == db["restaurants"][0]
    assert len(observed["identity_links"]) == len(observed["identity_events"]) == 1
    assert observed["identity_links"][0]["id"] == created.current.link_id
    assert observed["identity_links"][0]["state"] == "disabled"
    assert observed["identity_links"][0]["lifecycle_version"] == 1
    saved_event = identity_rows(db)[1][0]
    assert observed["create_event_anchors"] == [dict(
        create_event_id=created.receipt.event_id, create_command_ref=str(db["create_command"]),
        link_id=created.current.link_id, approval_ref=bridge.approval_reference(approval),
        request_fingerprint=saved_event["request_fingerprint"])]
    json.dumps(observed, allow_nan=False)
    assert db["engine"].pool.checkedout() == 0


def test_inspector_missing_or_invalid_identifiers_fail_without_mutation_or_open_transaction(onboarding_db):
    import app.verified_restaurant_onboarding_inspect as inspector

    db = onboarding_db
    receipt = run(db, verification.submit_verification_request, IDENTITY, submission(command_ref=uuid4()))
    before = database_snapshot(db["engine"])
    for request_id, user_id in [(uuid4(), db["user_id"]), (receipt.request_id, 2147483647),
                                ("invalid-uuid", db["user_id"]), (receipt.request_id, True),
                                (receipt.request_id, 0), (receipt.request_id, str(db["user_id"]))]:
        with Session(db["engine"]) as session:
            with pytest.raises((inspector.InspectionError, lifecycle.UserIdentityProvisioningError)):
                inspector.inspect_records(session, request_id=request_id, user_id=user_id)
            assert not session.in_transaction()
        assert database_snapshot(db["engine"]) == before
    assert db["engine"].pool.checkedout() == 0
