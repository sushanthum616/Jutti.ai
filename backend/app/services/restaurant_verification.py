"""Durable application/review evidence only; this module never grants restaurant access.

The independently composed review authorizer receives the locked immutable
submission and intended decision, verifies its own authority, and returns an audit
reference. A reference, callable, role or approval field alone proves no authority.
"""
import hashlib
import json

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.models.restaurant_verification import (
    RestaurantVerificationRequestRecord, RestaurantVerificationReview,
)
from app.repositories import restaurant_verification as repository
from app.schemas.restaurant_verification import (
    VerificationSubmit, VerificationStatus, VerificationSubmissionReceipt,
    VerificationSubmissionSnapshot, VerificationReviewRequest, VerificationReviewReceipt,
)

CLAIMS = ("restaurant_name", "restaurant_address", "contact_name", "contact_email", "relationship")


class RestaurantVerificationError(Exception):
    """Fixed category only; no stored claims, credentials or SQL."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _error(code):
    raise RestaurantVerificationError(code) from None


def _schema(schema, value):
    if isinstance(value, schema):
        raw = dict(vars(value))
        raw.update(value.__pydantic_extra__ or {})
        value = raw
    try:
        return schema.model_validate(value)
    except Exception:
        _error("invalid_input")


def _identity(identity):
    if type(identity) is not VerifiedCognitoIdentity:
        _error("invalid_identity")
    for value, maximum in ((identity.issuer, 512), (identity.subject, 128)):
        if (type(value) is not str or not 1 <= len(value) <= maximum
                or not value.strip() or "\x00" in value or any(c.isspace() for c in value)):
            _error("invalid_identity")
    return identity


def _hash(values):
    return hashlib.sha256(json.dumps(
        values, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode()).hexdigest()


def submission_fingerprint(identity, request):
    identity, request = _identity(identity), _schema(VerificationSubmit, request)
    return _hash({"version": 1, "kind": "restaurant_verification_submit",
                  "issuer": identity.issuer, "subject": identity.subject,
                  **request.model_dump(mode="json", exclude={"command_ref"})})


def review_fingerprint(reviewer_ref, snapshot, request):
    return _hash({"version": 1, "kind": "restaurant_verification_review",
                  "reviewer_ref": reviewer_ref, "issuer": snapshot.issuer,
                  "subject": snapshot.subject, "submission_fingerprint": snapshot.submission_fingerprint,
                  **request.model_dump(mode="json", exclude={"command_ref"})})


def _snapshot(row):
    try:
        result = VerificationSubmissionSnapshot.model_validate(dict(row))
        original = VerificationSubmit(command_ref=result.command_ref,
                                      **{name: getattr(result, name) for name in CLAIMS})
        identity = VerifiedCognitoIdentity(result.issuer, result.subject)
        if submission_fingerprint(identity, original) != result.submission_fingerprint:
            raise ValueError()
        return result
    except Exception:
        _error("request_state_inconsistent")


def _receipt(row):
    try:
        values = dict(row)
        values["review_id"] = values.pop("id")
        values.pop("review_fingerprint")
        return VerificationReviewReceipt.model_validate(values)
    except Exception:
        _error("request_state_inconsistent")


def _review_consistency(snapshot, row):
    if snapshot.state == "pending_review":
        if row is not None:
            _error("request_state_inconsistent")
        return
    if row is None:
        _error("request_state_inconsistent")
    receipt = _receipt(row)
    original = VerificationReviewRequest(**{
        field: getattr(receipt, field) for field in VerificationReviewRequest.model_fields})
    if (receipt.request_id != snapshot.id or receipt.issuer != snapshot.issuer
            or receipt.subject != snapshot.subject
            or receipt.submission_fingerprint != snapshot.submission_fingerprint
            or receipt.decision != snapshot.state or receipt.resulting_version != snapshot.version
            or receipt.occurred_at != snapshot.reviewed_at
            or review_fingerprint(receipt.reviewer_ref, snapshot, original) != row["review_fingerprint"]):
        _error("request_state_inconsistent")


def _status(snapshot):
    return VerificationStatus(
        request_id=snapshot.id, restaurant_name=snapshot.restaurant_name,
        restaurant_address=snapshot.restaurant_address, state=snapshot.state,
        version=snapshot.version, submitted_at=snapshot.submitted_at,
        reviewed_at=snapshot.reviewed_at,
    )


def _guard(session):
    if (not isinstance(session, Session) or session.in_transaction()
            or session.new or session.dirty or session.deleted):
        _error("invalid_session")
    try:
        engine = session.get_bind()
        if (not isinstance(engine, Engine) or engine.dialect.name != "postgresql"
                or getattr(session.get_bind, "__func__", None) is not Session.get_bind):
            _error("invalid_session")
        for model in (RestaurantVerificationRequestRecord, RestaurantVerificationReview):
            if (session.get_bind(mapper=model) is not engine
                    or session.get_bind(clause=model.__table__) is not engine):
                _error("invalid_session")
    except RestaurantVerificationError:
        raise
    except Exception:
        _error("invalid_session")


def _begin(session, *, read_only=False):
    session.connection(execution_options={"isolation_level": "READ COMMITTED"})
    session.execute(text("SET TRANSACTION READ ONLY" if read_only else "SET TRANSACTION READ WRITE"))
    session.execute(text("SET LOCAL statement_timeout = '5s'"))
    session.execute(text("SET LOCAL lock_timeout = '1s'"))


def _write(session, action):
    _guard(session)
    try:
        _begin(session)
        with session.no_autoflush:
            result = action()
    except BaseException as error:
        try:
            session.rollback()
        except BaseException:
            if isinstance(error, Exception):
                raise
            raise error
        if isinstance(error, DBAPIError) and getattr(error.orig, "sqlstate", None) in {
                "40001", "40P01", "55P03", "57014"}:
            _error("verification_unavailable")
        raise
    try:
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        _error("commit_outcome_unknown")
    return result


def submit_verification_request(session, identity, request):
    identity, request = _identity(identity), _schema(VerificationSubmit, request)
    fingerprint = submission_fingerprint(identity, request)

    def submit():
        repository.lock_command(session, "submit", request.command_ref)
        repository.lock_applicant(session, identity.issuer, identity.subject)
        row = repository.submission_by_command(session, request.command_ref)
        if row is not None:
            if row["issuer"] != identity.issuer or row["subject"] != identity.subject:
                _error("request_conflict")
            snapshot = _snapshot(row)
            if snapshot.submission_fingerprint != fingerprint:
                _error("request_conflict")
        else:
            if repository.submission_by_applicant(session, identity.issuer, identity.subject) is not None:
                _error("request_conflict")
            row = repository.insert_submission(session, dict(
                issuer=identity.issuer, subject=identity.subject, submission_fingerprint=fingerprint,
                **request.model_dump(),
            ))
            snapshot = _snapshot(row)
        return VerificationSubmissionReceipt(
            request_id=snapshot.id, command_ref=snapshot.command_ref, submitted_at=snapshot.submitted_at,
        )

    return _write(session, submit)


def get_own_verification_status(session, identity):
    identity = _identity(identity)
    _guard(session)
    try:
        _begin(session, read_only=True)
        with session.no_autoflush:
            pair = repository.own_snapshot(session, identity.issuer, identity.subject)
            if pair is None:
                return None
            snapshot = _snapshot(pair[0])
            if snapshot.issuer != identity.issuer or snapshot.subject != identity.subject:
                _error("request_state_inconsistent")
            _review_consistency(snapshot, pair[1])
            return _status(snapshot)
    finally:
        session.rollback()


def review_verification_request(session, request, *, authorize):
    request = _schema(VerificationReviewRequest, request)
    if not callable(authorize):
        _error("review_not_authorized")

    def review():
        repository.lock_command(session, "review", request.command_ref)
        row = repository.lock_submission(session, request.request_id)
        if row is None:
            _error("request_not_found")
        snapshot = _snapshot(row)
        try:
            reviewer_ref = authorize(request, snapshot)
            if (type(reviewer_ref) is not str or not 1 <= len(reviewer_ref) <= 255
                    or not reviewer_ref.strip() or "\x00" in reviewer_ref):
                raise ValueError()
        except Exception:
            _error("review_not_authorized")
        fingerprint = review_fingerprint(reviewer_ref, snapshot, request)
        saved = repository.review_by_command(session, request.command_ref)
        if saved is not None:
            if saved["request_id"] != request.request_id:
                _error("review_conflict")
            _review_consistency(snapshot, saved)
            if saved["review_fingerprint"] != fingerprint:
                _error("review_conflict")
            return _receipt(saved)
        _review_consistency(snapshot, repository.review_by_request(session, snapshot.id))
        if snapshot.version != request.expected_version or snapshot.state != "pending_review":
            _error("review_conflict")
        receipt = repository.insert_review(session, dict(
            **request.model_dump(), issuer=snapshot.issuer, subject=snapshot.subject,
            submission_fingerprint=snapshot.submission_fingerprint, resulting_version=2,
            reviewer_ref=reviewer_ref, review_fingerprint=fingerprint,
        ))
        changed = repository.finish_review(session, snapshot.id, request.decision, receipt["occurred_at"])
        if changed is None:
            _error("request_state_inconsistent")
        _review_consistency(_snapshot(changed), receipt)
        return _receipt(receipt)

    return _write(session, review)
