"""Verification contracts without persistence, provider, or network calls."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.schemas.restaurant_verification import (
    VerificationSubmit, VerificationStatus, VerificationSubmissionReceipt,
    VerificationReviewRequest, VerificationReviewReceipt, VerificationSubmissionSnapshot,
)

NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)
CLAIMS = dict(restaurant_name=" Cafe ", restaurant_address=" 12 Main St ",
              contact_name=" Alice ", contact_email="alice@example.test", relationship=" Owner ")
SUBMIT = dict(command_ref=uuid4(), **CLAIMS)
REVIEW = dict(command_ref=uuid4(), request_id=uuid4(), expected_version=1,
              decision="verified_pending_provisioning", business_evidence_ref="business:1",
              authority_evidence_ref="authority:1", reason=" Documents checked ")
SNAPSHOT = dict(id=uuid4(), **SUBMIT, issuer="https://issuer.test", subject="opaque",
                submission_fingerprint="a" * 64, state="pending_review", version=1,
                submitted_at=NOW, reviewed_at=None)


def test_submission_preserves_claims_and_has_no_caller_identity_or_restaurant_id():
    result = VerificationSubmit(**SUBMIT)
    assert result.restaurant_name == " Cafe "
    assert result.relationship == " Owner "
    assert set(VerificationSubmit.model_fields) == set(SUBMIT)
    for field in ("issuer", "subject", "restaurant_id", "user_id", "state", "website"):
        with pytest.raises(ValidationError):
            VerificationSubmit(**SUBMIT, **{field: "caller-value"})
    with pytest.raises(ValidationError):
        result.restaurant_name = "changed"


@pytest.mark.parametrize("field", CLAIMS)
@pytest.mark.parametrize("value", ["", " \t\n", "x\x00y", 1, True])
def test_claims_reject_blank_null_and_coercion(field, value):
    with pytest.raises(ValidationError):
        VerificationSubmit(**{**SUBMIT, field: value})


@pytest.mark.parametrize("email", ["bad", "a@b", "a @b.test", "a@b..test", "a@@b.test", "a@.test"])
def test_contact_syntax_is_basic_and_not_identity_verification(email):
    with pytest.raises(ValidationError):
        VerificationSubmit(**{**SUBMIT, "contact_email": email})


@pytest.mark.parametrize("value", [1, True, b"00000000-0000-0000-0000-000000000001",
                                   "00000000000000000000000000000001"])
def test_command_uuid_requires_explicit_hyphenated_form(value):
    with pytest.raises(ValidationError):
        VerificationSubmit(**{**SUBMIT, "command_ref": value})


def test_canonical_uuid_and_json_roundtrip():
    command = "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA"
    result = VerificationSubmit(**{**SUBMIT, "command_ref": command})
    assert result.command_ref == UUID(command)
    snapshot = VerificationSubmissionSnapshot(**SNAPSHOT)
    assert VerificationSubmissionSnapshot.model_validate_json(snapshot.model_dump_json()) == snapshot


@pytest.mark.parametrize("field", ["issuer", "subject"])
@pytest.mark.parametrize("value", ["", " ", "a b", "a	b", "a\x00b", 12])
def test_snapshot_identity_is_exact_opaque_text(field, value):
    with pytest.raises(ValidationError):
        VerificationSubmissionSnapshot(**{**SNAPSHOT, field: value})


def test_status_exposes_only_public_claims_and_matches_lifecycle():
    public = dict(request_id=SNAPSHOT["id"], restaurant_name=CLAIMS["restaurant_name"],
                  restaurant_address=CLAIMS["restaurant_address"], state="pending_review",
                  version=1, submitted_at=NOW, reviewed_at=None)
    assert VerificationStatus(**public).version == 1
    assert VerificationStatus(**{**public, "state": "rejected", "version": 2, "reviewed_at": NOW}).version == 2
    for changes in ({"version": 2}, {"version": True}, {"reviewed_at": NOW},
                    {"state": "rejected"}, {"state": "approved"}):
        with pytest.raises(ValidationError):
            VerificationStatus(**{**public, **changes})
    with pytest.raises(ValidationError):
        VerificationStatus(**public, contact_email="private@example.test")


@pytest.mark.parametrize("value", [NOW.replace(tzinfo=None), 123, True, "123", "2026-01-02"])
def test_timestamps_reject_naive_and_numeric_input(value):
    with pytest.raises(ValidationError):
        VerificationSubmissionSnapshot(**{**SNAPSHOT, "submitted_at": value})


def test_receipts_retain_historical_results_and_no_review_fingerprint():
    receipt = VerificationSubmissionReceipt(request_id=uuid4(), command_ref=uuid4(), submitted_at=NOW)
    assert receipt.status_at_submission == "pending_review"
    review = VerificationReviewReceipt(**REVIEW, review_id=1, issuer="issuer", subject="subject",
        submission_fingerprint="a" * 64, resulting_version=2, reviewer_ref="reviewer:1", occurred_at=NOW)
    assert review.review_id == 1
    with pytest.raises(ValidationError):
        VerificationReviewReceipt(**{**review.model_dump(), "review_id": True})
    with pytest.raises(ValidationError):
        VerificationReviewReceipt(**review.model_dump(), review_fingerprint="a" * 64)


@pytest.mark.parametrize("field,value", [("expected_version", True), ("expected_version", "1"),
    ("expected_version", 2), ("decision", "verified"), ("business_evidence_ref", " "),
    ("authority_evidence_ref", "x\x00y"), ("reason", ""), ("reason", "r" * 501)])
def test_review_validation(field, value):
    with pytest.raises(ValidationError):
        VerificationReviewRequest(**{**REVIEW, field: value})


def test_frozen_instance_revalidation_rejects_constructed_bypass():
    invalid = VerificationSubmit.model_construct(**{**SUBMIT, "restaurant_name": " "})
    with pytest.raises(ValidationError):
        VerificationSubmit.model_validate(invalid)
