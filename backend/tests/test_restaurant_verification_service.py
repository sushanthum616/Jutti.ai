"""Pure immutable-claim/evidence and ownership checks, with connections forbidden."""
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.schemas.restaurant_verification import VerificationSubmit, VerificationReviewRequest
from app.services import restaurant_verification as service
from test_current_user_api import no_network_or_database

IDENTITY = VerifiedCognitoIdentity("https://issuer.example.test/pool", "SyntheticApplicant")
STAMP = datetime(2026,1,1,tzinfo=timezone.utc)


def submission(**changes):
    values = dict(command_ref=UUID("00000000-0000-4000-8000-000000000001"),
                  restaurant_name="Synthetic Cafe", restaurant_address="1 Example St",
                  contact_name="Example Applicant", contact_email="applicant@example.test",
                  relationship="Authorized manager")
    return VerificationSubmit(**dict(values,**changes))


def stored(**changes):
    request=submission()
    return dict(dict(id=UUID("00000000-0000-4000-8000-000000000002"),
                     issuer=IDENTITY.issuer,subject=IDENTITY.subject,
                     submission_fingerprint=service.submission_fingerprint(IDENTITY,request),
                     **request.model_dump(),state="pending_review",version=1,
                     submitted_at=STAMP,reviewed_at=None),**changes)


def review(**changes):
    values=dict(command_ref=UUID("00000000-0000-4000-8000-000000000003"),
                request_id=stored()["id"],expected_version=1,
                decision="verified_pending_provisioning",business_evidence_ref="case:business",
                authority_evidence_ref="case:authority",reason="Independently reviewed")
    return VerificationReviewRequest(**dict(values,**changes))


@pytest.mark.parametrize("field,value", [
    ("restaurant_name","Different cafe"),("restaurant_address","2 Example St"),
    ("contact_name","Different person"),("contact_email","different@example.test"),
    ("relationship","Different authority"),
])
def test_each_changed_claim_changes_fingerprint_and_tampered_snapshot_fails(field,value):
    assert service.submission_fingerprint(IDENTITY,submission()) != service.submission_fingerprint(IDENTITY,submission(**{field:value}))
    with pytest.raises(service.RestaurantVerificationError,match="request_state_inconsistent"):
        service._snapshot(stored(**{field:value}))


def test_command_is_lookup_key_and_exact_identity_is_part_of_fingerprint():
    original=service.submission_fingerprint(IDENTITY,submission())
    assert original==service.submission_fingerprint(IDENTITY,submission(command_ref=UUID(int=15)))
    assert original!=service.submission_fingerprint(VerifiedCognitoIdentity(IDENTITY.issuer,"AnotherApplicant"),submission())
    assert original!=service.submission_fingerprint(VerifiedCognitoIdentity("https://other.example.test/pool",IDENTITY.subject),submission())


@pytest.mark.parametrize("identity", [None,Mock(issuer=IDENTITY.issuer,subject=IDENTITY.subject),
    VerifiedCognitoIdentity(IDENTITY.issuer,"bad subject"),VerifiedCognitoIdentity(IDENTITY.issuer,""),
    VerifiedCognitoIdentity(IDENTITY.issuer,"x"*129)])
def test_invalid_identity_leaves_session_untouched(identity):
    session=Mock()
    with pytest.raises(service.RestaurantVerificationError):
        service.submit_verification_request(session,identity,submission())
    assert not session.mock_calls


def test_constructed_approval_fields_are_rejected_before_any_session_use():
    request=submission().model_copy(update={"approved":True,"restaurant_id":1})
    session=Mock()
    with pytest.raises(service.RestaurantVerificationError,match="invalid_input"):
        service.submit_verification_request(session,IDENTITY,request)
    assert not session.mock_calls


@pytest.mark.parametrize("state", ["transaction","pending","wrong_engine"])
def test_internal_service_rejects_borrowed_or_non_postgres_sessions_without_cleanup(state):
    engine=create_engine("sqlite://" if state=="wrong_engine" else "postgresql+psycopg://unused:unused@127.0.0.1:1/unconnected")
    session=Session(engine)
    if state=="transaction":session.begin()
    if state=="pending":
        from app.models.restaurant_verification import RestaurantVerificationRequestRecord
        session.add(RestaurantVerificationRequestRecord())
    session.rollback=Mock()
    session.close=Mock()
    try:
        with pytest.raises(service.RestaurantVerificationError,match="invalid_session"):
            service.submit_verification_request(session,IDENTITY,submission())
        session.rollback.assert_not_called()
        session.close.assert_not_called()
    finally:
        Session.close(session)


def test_failed_commit_never_claims_rollback_proved_no_write(monkeypatch):
    session=Session(create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unconnected"))
    monkeypatch.setattr(service,"_begin",Mock())
    session.commit=Mock(side_effect=RuntimeError("private transport failure"))
    session.rollback=Mock()
    with pytest.raises(service.RestaurantVerificationError,match="commit_outcome_unknown"):
        service._write(session,lambda:"not confirmed")
    session.rollback.assert_called_once_with()
    Session.close(session)


def test_review_fingerprint_covers_evidence_decision_and_reviewer():
    snapshot=service._snapshot(stored())
    original=service.review_fingerprint("trusted-reviewer",snapshot,review())
    for changes in [dict(business_evidence_ref="case:other"),dict(authority_evidence_ref="case:other"),
                    dict(reason="Different reason"),dict(decision="rejected")]:
        assert original!=service.review_fingerprint("trusted-reviewer",snapshot,review(**changes))
    assert original!=service.review_fingerprint("different-reviewer",snapshot,review())


def test_process_control_during_work_rolls_back_owned_transaction(monkeypatch):
    session=Session(create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unconnected"))
    monkeypatch.setattr(service,"_begin",Mock())
    session.rollback=Mock();session.commit=Mock()
    def interrupt():raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):service._write(session,interrupt)
    session.rollback.assert_called_once_with();session.commit.assert_not_called()
    Session.close(session)
