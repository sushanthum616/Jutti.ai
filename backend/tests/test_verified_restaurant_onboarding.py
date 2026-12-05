"""Offline bridge acceptance using the real identity lifecycle and evidence helpers."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.services.verified_restaurant_onboarding as bridge
import app.services.user_identity_provisioning as lifecycle
from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.schemas.restaurant_verification import VerificationSubmit, VerificationReviewRequest
from app.services import restaurant_verification as verification
from test_user_identity_provisioning import setup as identity_setup, lifecycle as later_lifecycle
from test_current_user_api import no_network_or_database


@pytest.fixture
def setup(identity_setup, monkeypatch):
    old_session, identity_request, _, rows, user = identity_setup
    # Real conventional get_bind with an inert Engine; no connection is opened.
    engine = MagicMock(spec=Engine)
    engine.dialect = SimpleNamespace(name="postgresql")
    session = Session(engine)
    for method in ("begin", "commit", "rollback", "connection"):
        setattr(session, method, Mock())
    session.connection.return_value = old_session.connection.return_value
    session.in_transaction = Mock(return_value=False)
    for method in ("get_identity_command", "lock_identity_claims"):
        monkeypatch.setattr(bridge.identity_repository, method, getattr(lifecycle, method))

    def activate(session, link_id, version):
        row = rows["links"][0]
        assert row["id"] == link_id and row["lifecycle_version"] == version
        row.update(state="active", lifecycle_version=version + 1)
        return dict(row)

    monkeypatch.setattr(lifecycle, "activate_identity_link", activate)
    identity = VerifiedCognitoIdentity(identity_request.issuer, identity_request.subject)
    submission = VerificationSubmit(command_ref=uuid4(), restaurant_name="Claimed Cafe",
        restaurant_address="Claimed address", contact_name="Applicant",
        contact_email="applicant@example.test", relationship="Owner claim")
    now = datetime.now(timezone.utc)
    request_id = uuid4()
    snapshot = dict(id=request_id, issuer=identity.issuer, subject=identity.subject,
        **submission.model_dump(), submission_fingerprint=verification.submission_fingerprint(identity, submission),
        state="verified_pending_provisioning", version=2, submitted_at=now, reviewed_at=now)
    review_request = VerificationReviewRequest(command_ref=uuid4(), request_id=request_id,
        expected_version=1, decision="verified_pending_provisioning", business_evidence_ref="private-business-ref",
        authority_evidence_ref="private-authority-ref", reason="Reviewed independently")
    snapshot_model = verification._snapshot(snapshot)
    review = dict(id=7, **review_request.model_dump(), issuer=identity.issuer, subject=identity.subject,
        submission_fingerprint=snapshot["submission_fingerprint"], resulting_version=2,
        reviewer_ref="independent-reviewer", occurred_at=now,
        review_fingerprint=verification.review_fingerprint("independent-reviewer", snapshot_model, review_request))
    monkeypatch.setattr(bridge.verification_repository, "lock_submission", Mock(return_value=snapshot))
    monkeypatch.setattr(bridge.verification_repository, "review_by_request", Mock(return_value=review))
    approval = bridge.VerifiedRestaurantApproval(request_id=request_id, review_id=7,
        issuer=identity.issuer, subject=identity.subject,
        submission_fingerprint=snapshot["submission_fingerprint"], review_fingerprint=review["review_fingerprint"],
        user_id=1, restaurant_id=2, role="manager", is_active=True)
    policy = Mock(return_value="independent-onboarding-operator")
    data = SimpleNamespace(session=session, approval=approval, rows=rows, user=user, policy=policy,
        snapshot=snapshot, review=review, create_command=uuid4(), activate_command=uuid4(),
        identity_setup=(session, identity_request, policy, rows, user))
    return data


def create(data, **kwargs):
    return bridge.create_verified_identity(data.session, kwargs.pop("approval", data.approval),
        command_ref=kwargs.pop("command_ref", data.create_command),
        reason=kwargs.pop("reason", "Approved onboarding create"),
        authorize=kwargs.pop("authorize", data.policy), **kwargs)


def activate(data, **kwargs):
    return bridge.activate_verified_identity(data.session, kwargs.pop("approval", data.approval),
        command_ref=kwargs.pop("command_ref", data.activate_command),
        create_command_ref=kwargs.pop("create_command_ref", data.create_command),
        create_event_id=kwargs.pop("create_event_id", data.rows["events"][0]["id"]),
        link_id=kwargs.pop("link_id", data.rows["links"][0]["id"]),
        reason=kwargs.pop("reason", "Approved onboarding activation"),
        authorize=kwargs.pop("authorize", data.policy), **kwargs)


def rejection(action, code=None):
    with pytest.raises((bridge.VerifiedRestaurantOnboardingError,
                        lifecycle.UserIdentityProvisioningError)) as caught:
        action()
    if code:
        assert caught.value.code == code
    assert str(caught.value) == caught.value.code
    assert caught.value.__cause__ is None


def test_create_disabled_then_separate_first_activation_preserve_target(setup):
    created = create(setup)
    assert created.current.state == "disabled" and created.current.lifecycle_version == 1
    assert created.receipt.outcome == "applied"
    assert setup.session.begin.call_count == setup.session.commit.call_count == 1
    intended, target, snapshot, review = setup.policy.call_args.args
    assert type(intended) is bridge.UserIdentityCreateRequest
    assert target == lifecycle.IdentityCreateTarget(1, 2, "manager", True)
    assert snapshot.id == setup.approval.request_id and review.review_id == setup.approval.review_id
    with pytest.raises(FrozenInstanceError):
        target.role = "owner"
    with pytest.raises(Exception):
        snapshot.state = "pending_review"
    setup.session.rollback.assert_not_called()
    activated = activate(setup)
    assert activated.current.state == "active" and activated.current.lifecycle_version == 2
    assert activated.receipt.expected_version == 1
    assert type(setup.policy.call_args.args[0]) is bridge.UserIdentityActivateRequest
    assert setup.session.begin.call_count == setup.session.commit.call_count == 2
    assert setup.user == {"id": 1, "restaurant_id": 2, "role": "manager", "is_active": True}
    assert len(setup.rows["events"]) == 2
    assert created.receipt.approval_ref == activated.receipt.approval_ref == bridge.approval_reference(setup.approval)


def test_canonical_reference_exposes_anchor_and_binds_all_policy_facts(setup):
    reference = bridge.approval_reference(setup.approval)
    assert reference.startswith(f"rv1:{setup.approval.request_id}:7:2:manager:")
    assert len(reference) <= 255
    for changes in [dict(user_id=2), dict(restaurant_id=3), dict(role="owner"),
                    dict(subject="another-applicant"), dict(review_fingerprint="f" * 64)]:
        assert bridge.approval_reference(replace(setup.approval, **changes)) != reference


@pytest.mark.parametrize("changes", [dict(request_id="not-uuid"), dict(review_id=True),
    dict(user_id=0), dict(restaurant_id=-1), dict(role="staff"), dict(role="Owner"),
    dict(is_active=False), dict(is_active=1), dict(issuer="bad issuer"), dict(subject="x" * 129),
    dict(subject="x" + chr(0)), dict(review_fingerprint="not-a-digest")])
def test_strict_approval_rejects_invalid_scope(setup, changes):
    rejection(lambda: replace(setup.approval, **changes), "onboarding_input_invalid")
    setup.session.begin.assert_not_called()


def test_approval_revalidated_after_frozen_constructor_bypass(setup):
    object.__setattr__(setup.approval, "role", "staff")
    rejection(lambda: create(setup), "onboarding_input_invalid")
    setup.session.begin.assert_not_called()


def test_create_and_activation_recovery_reauthorize_each_time(setup):
    created = create(setup)
    assert create(setup) == created
    activated = activate(setup)
    assert activate(setup) == activated
    assert len(setup.rows["events"]) == 2 and setup.policy.call_count == 4
    setup.policy.side_effect = PermissionError("private policy detail")
    rejection(lambda: create(setup), "identity_operator_not_authorized")
    rejection(lambda: activate(setup), "identity_operator_not_authorized")
    assert len(setup.rows["events"]) == 2


def test_old_activation_recovery_after_disable_never_reactivates(setup):
    create(setup)
    activated = activate(setup)
    later_lifecycle(setup.identity_setup, "disable")
    result = activate(setup)
    assert result.receipt == activated.receipt
    assert result.current.state == "disabled" and result.current.lifecycle_version == 3
    assert len(setup.rows["events"]) == 3
    rejection(lambda: activate(setup, command_ref=uuid4()), "identity_version_conflict")
    assert setup.rows["links"][0]["state"] == "disabled"


@pytest.mark.parametrize("changed", ["role", "restaurant_id", "is_active"])
def test_changed_locked_target_fails_before_any_identity_write(setup, changed):
    setup.user[changed] = {"role": "owner", "restaurant_id": 3, "is_active": False}[changed]
    rejection(lambda: create(setup), "identity_operator_not_authorized")
    assert not setup.rows["events"] and not setup.rows["links"]
    setup.policy.assert_not_called()
    setup.session.commit.assert_not_called()
    setup.session.rollback.assert_called_once()


@pytest.mark.parametrize("corruption", ["pending", "rejected", "missing_review", "review_digest",
    "submission_digest", "review_id", "applicant", "expected_review_digest"])
def test_unapproved_or_inconsistent_source_rejected(setup, corruption):
    if corruption == "pending":
        setup.snapshot.update(state="pending_review", version=1, reviewed_at=None)
    elif corruption == "rejected":
        setup.snapshot["state"] = "rejected"
    elif corruption == "missing_review":
        bridge.verification_repository.review_by_request.return_value = None
    elif corruption == "review_digest":
        setup.review["review_fingerprint"] = "f" * 64
    elif corruption == "submission_digest":
        setup.snapshot["submission_fingerprint"] = "f" * 64
    elif corruption == "review_id":
        setup.review["id"] = 8
    elif corruption == "applicant":
        setup.approval = replace(setup.approval, subject="other-subject")
    else:
        setup.approval = replace(setup.approval, review_fingerprint="f" * 64)
    rejection(lambda: create(setup), "identity_operator_not_authorized")
    assert not setup.rows["events"] and not setup.rows["links"]
    setup.policy.assert_not_called()
    setup.session.commit.assert_not_called()


def test_missing_policy_or_invalid_command_stops_before_transaction(setup):
    rejection(lambda: create(setup, authorize=None), "onboarding_operator_not_authorized")
    rejection(lambda: create(setup, command_ref=True), "onboarding_input_invalid")
    setup.session.begin.assert_not_called()


def test_new_create_command_cannot_adopt_even_matching_existing_disabled_link(setup):
    create(setup)
    rejection(lambda: create(setup, command_ref=uuid4()), "identity_operator_not_authorized")
    assert len(setup.rows["events"]) == 1


@pytest.mark.parametrize("corruption", ["missing", "event_id", "link_id", "fingerprint", "approval_ref", "no_change"])
def test_activation_requires_durable_original_create_anchor(setup, corruption):
    create(setup)
    kwargs = {}
    event = setup.rows["events"][0]
    if corruption == "missing": kwargs["create_command_ref"] = uuid4()
    elif corruption == "event_id": kwargs["create_event_id"] = event["id"] + 1
    elif corruption == "link_id": kwargs["link_id"] = event["link_id"] + 1
    elif corruption == "fingerprint": event["request_fingerprint"] = "f" * 64
    elif corruption == "approval_ref": event["approval_ref"] = "unrelated"
    elif corruption == "no_change": event["outcome"] = "no_change"
    rejection(lambda: activate(setup, **kwargs), "identity_operator_not_authorized")
    assert setup.rows["links"][0]["state"] == "disabled"
    assert len(setup.rows["events"]) == 1


def test_activation_rechecks_source_and_target_after_creation(setup):
    create(setup)
    setup.user["restaurant_id"] = 3
    rejection(lambda: activate(setup), "identity_operator_not_authorized")
    assert setup.rows["links"][0]["state"] == "disabled"


@pytest.mark.parametrize("model_name", ["User", "UserIdentityEvent", "UserIdentityLink",
    "RestaurantVerificationRequestRecord", "RestaurantVerificationReview"])
@pytest.mark.parametrize("binding", ["mapper", "table"])
def test_every_model_must_share_default_engine_without_cleaning_borrowed_work(setup, model_name, binding):
    model = getattr(bridge, model_name)
    alternate = MagicMock(spec=Engine)
    candidate = Session(setup.session.get_bind(), binds={model if binding == "mapper" else model.__table__: alternate})
    candidate.rollback = Mock()
    candidate.close = Mock()
    rejection(lambda: bridge.create_verified_identity(candidate, setup.approval,
        command_ref=setup.create_command, reason="reviewed", authorize=setup.policy), "onboarding_session_invalid")
    candidate.rollback.assert_not_called()
    candidate.close.assert_not_called()
    setup.policy.assert_not_called()


def test_nonconventional_or_borrowed_session_untouched(setup):
    setup.session.get_bind = Mock(return_value=setup.session.get_bind())
    rejection(lambda: create(setup), "onboarding_session_invalid")
    setup.session.begin.assert_not_called()
    setup.session.rollback.assert_not_called()
    setup.session.commit.assert_not_called()


@pytest.mark.parametrize("borrowed", ["transaction", "new", "dirty", "deleted"])
def test_borrowed_session_admission_never_begins_or_cleans_up(setup, monkeypatch, borrowed):
    if borrowed == "transaction":
        setup.session.in_transaction.return_value = True
    else:
        monkeypatch.setattr(Session, borrowed, property(lambda session: {object()}))
    rejection(lambda: create(setup), "onboarding_session_invalid")
    setup.session.begin.assert_not_called()
    setup.session.rollback.assert_not_called()
    setup.session.commit.assert_not_called()


def test_source_and_policy_execute_after_existing_command_user_locks_on_same_session(setup, monkeypatch):
    events = []
    def command(session, command_ref):
        assert session is setup.session and command_ref == setup.create_command
        events.append("command")
    def user(session, user_id):
        assert session is setup.session and user_id == 1
        events.append("user")
        return setup.user
    def source(session, request_id):
        assert session is setup.session and request_id == setup.approval.request_id
        events.append("verification")
        assert events[:2] == ["command", "user"]
        return setup.snapshot
    def policy(intended, target, snapshot, review):
        events.append("policy")
        assert snapshot.id == setup.approval.request_id
        return "independent-onboarding-operator"
    monkeypatch.setattr(lifecycle, "lock_identity_command", command)
    monkeypatch.setattr(lifecycle, "lock_identity_user", user)
    monkeypatch.setattr(bridge.verification_repository, "lock_submission", source)
    create(setup, authorize=policy)
    assert events == ["command", "user", "verification", "policy"]
    setup.session.begin.assert_called_once_with()
    setup.session.commit.assert_called_once_with()


def test_activation_cannot_reanchor_another_approved_target_grant(setup):
    create(setup)
    # A policy document for a different target yields a different durable anchor,
    # even if the caller makes the currently locked User match that new scope.
    setup.approval = replace(setup.approval, restaurant_id=3)
    setup.user["restaurant_id"] = 3
    rejection(lambda: activate(setup), "identity_operator_not_authorized")
    assert setup.rows["links"][0]["state"] == "disabled"
    assert len(setup.rows["events"]) == 1
