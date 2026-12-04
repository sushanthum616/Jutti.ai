"""Internal verification-to-identity bridge; no public route or transaction owner.

The mandatory independently trusted policy must authorize the exact intended
identity command, locked target, immutable application and reviewed evidence.
An approval object or audit reference alone never proves authority. The existing
identity lifecycle owns the single transaction and durable command evidence.
"""
from dataclasses import dataclass, fields
import hashlib
import json
import re
from uuid import UUID

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import User, UserIdentityEvent, UserIdentityLink
from app.models.restaurant_verification import (
    RestaurantVerificationRequestRecord, RestaurantVerificationReview,
)
from app.repositories import restaurant_verification as verification_repository
from app.repositories import user_identity_provisioning as identity_repository
from app.schemas.user_identity import UserIdentityCreateRequest, UserIdentityActivateRequest
from app.services import restaurant_verification as verification
from app.services.user_identity_create import match_identity_create_evidence
from app.services.user_identity_provisioning import (
    IdentityCreateTarget, create_user_identity_link, activate_user_identity_link,
)


class VerifiedRestaurantOnboardingError(Exception):
    """Fixed failure category without application, audit or SQL details."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _error(code):
    raise VerifiedRestaurantOnboardingError(code) from None


@dataclass(frozen=True)
class VerifiedRestaurantApproval:
    request_id: UUID
    review_id: int
    issuer: str
    subject: str
    submission_fingerprint: str
    review_fingerprint: str
    user_id: int
    restaurant_id: int
    role: str
    is_active: bool

    def __post_init__(self):
        if type(self.request_id) is not UUID:
            _error("onboarding_input_invalid")
        for value in (self.review_id, self.user_id, self.restaurant_id):
            if type(value) is not int or value <= 0 or value > 9223372036854775807:
                _error("onboarding_input_invalid")
        for value, limit in ((self.issuer, 512), (self.subject, 128)):
            if (type(value) is not str or not 1 <= len(value) <= limit
                    or any(c.isspace() or ord(c) < 32 for c in value)):
                _error("onboarding_input_invalid")
        for value in (self.submission_fingerprint, self.review_fingerprint):
            if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                _error("onboarding_input_invalid")
        if type(self.role) is not str or self.role not in {"owner", "manager"}:
            _error("onboarding_input_invalid")
        if type(self.is_active) is not bool or not self.is_active:
            _error("onboarding_input_invalid")


def _approval(value):
    if type(value) is not VerifiedRestaurantApproval:
        _error("onboarding_input_invalid")
    try:
        # Revalidate attributes even if a caller bypassed the frozen constructor.
        if set(vars(value)) != {field.name for field in fields(VerifiedRestaurantApproval)}:
            _error("onboarding_input_invalid")
        return VerifiedRestaurantApproval(**vars(value))
    except VerifiedRestaurantOnboardingError:
        raise
    except Exception:
        _error("onboarding_input_invalid")


def approval_reference(approval):
    """Canonical reversible review/target identifiers plus a context digest."""
    approval = _approval(approval)
    payload = {"version": 1, "kind": "verified_restaurant_onboarding",
               **{field.name: getattr(approval, field.name) for field in fields(approval)}}
    payload["request_id"] = str(approval.request_id)
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode("utf-8")).hexdigest()
    result = (f"rv1:{approval.request_id}:{approval.review_id}:"
              f"{approval.restaurant_id}:{approval.role}:{digest}")
    if len(result) > 255:
        _error("onboarding_input_invalid")
    return result


def _guard(session):
    try:
        if (not isinstance(session, Session) or session.in_transaction()
                or session.new or session.dirty or session.deleted
                or getattr(session.get_bind, "__func__", None) is not Session.get_bind):
            _error("onboarding_session_invalid")
        engine = session.get_bind()
        if not isinstance(engine, Engine) or engine.dialect.name != "postgresql":
            _error("onboarding_session_invalid")
        for model in (User, UserIdentityEvent, UserIdentityLink,
                      RestaurantVerificationRequestRecord, RestaurantVerificationReview):
            if (session.get_bind(mapper=model) is not engine
                    or session.get_bind(clause=model.__table__) is not engine):
                _error("onboarding_session_invalid")
    except VerifiedRestaurantOnboardingError:
        raise
    except Exception:
        _error("onboarding_session_invalid")


def _source(session, approval, request, target):
    row = verification_repository.lock_submission(session, approval.request_id)
    if row is None:
        _error("onboarding_approval_invalid")
    snapshot = verification._snapshot(row)
    review = verification_repository.review_by_request(session, approval.request_id)
    verification._review_consistency(snapshot, review)
    if (snapshot.id != approval.request_id
            or snapshot.state != "verified_pending_provisioning" or snapshot.version != 2
            or snapshot.issuer != approval.issuer or snapshot.subject != approval.subject
            or snapshot.submission_fingerprint != approval.submission_fingerprint
            or review is None or type(review["id"]) is not int
            or review["id"] != approval.review_id
            or review["review_fingerprint"] != approval.review_fingerprint
            or request.issuer != snapshot.issuer or request.subject != snapshot.subject
            or request.user_id != approval.user_id
            or type(target) is not IdentityCreateTarget
            or target != IdentityCreateTarget(approval.user_id, approval.restaurant_id,
                                              approval.role, approval.is_active)):
        _error("onboarding_approval_invalid")
    return snapshot, verification._receipt(review)


def _original_create(session, approval, request, *, create_command_ref, create_event_id, link_id):
    saved = identity_repository.get_identity_command(session, create_command_ref)
    if saved is None:
        _error("onboarding_anchor_invalid")
    try:
        original = UserIdentityCreateRequest.model_validate({
            key: saved[key] for key in UserIdentityCreateRequest.model_fields})
        if (not match_identity_create_evidence(saved, saved["operator_ref"], original)
                or saved["id"] != create_event_id or saved["link_id"] != link_id
                or saved["action"] != "create" or saved["outcome"] != "applied"
                or saved["resulting_state"] != "disabled" or saved["resulting_version"] != 1
                or saved["previous_state"] is not None or saved["previous_version"] is not None
                or saved["previous_user_is_active"] is not True
                or saved["resulting_user_is_active"] is not True
                or original.command_ref != create_command_ref
                or original.user_id != request.user_id or original.issuer != request.issuer
                or original.subject != request.subject
                or original.approval_ref != approval_reference(approval)):
            _error("onboarding_anchor_invalid")
    except VerifiedRestaurantOnboardingError:
        raise
    except Exception:
        _error("onboarding_anchor_invalid")


def create_verified_identity(session, approval, *, command_ref, reason, authorize):
    """Create only a new disabled v1 link, or recover this exact original command."""
    approval = _approval(approval)
    if not callable(authorize):
        _error("onboarding_operator_not_authorized")
    try:
        request = UserIdentityCreateRequest(command_ref=command_ref, user_id=approval.user_id,
            issuer=approval.issuer, subject=approval.subject,
            approval_ref=approval_reference(approval), reason=reason)
    except Exception:
        _error("onboarding_input_invalid")
    _guard(session)

    def checked_authorize(intended, target):
        snapshot, review = _source(session, approval, intended, target)
        operator_ref = authorize(intended, target, snapshot, review)
        saved = identity_repository.get_identity_command(session, intended.command_ref)
        links = identity_repository.lock_identity_claims(
            session, intended.user_id, intended.issuer, intended.subject)
        if links:
            if (saved is None or len(links) != 1
                    or saved["action"] != "create" or saved["outcome"] != "applied"
                    or saved["link_id"] != links[0]["id"]
                    or not match_identity_create_evidence(saved, operator_ref, intended)):
                _error("onboarding_existing_link")
        elif saved is not None:
            _error("onboarding_anchor_invalid")
        return operator_ref

    return create_user_identity_link(session, request, authorize=checked_authorize)


def activate_verified_identity(session, approval, *, command_ref, create_command_ref,
                               create_event_id, link_id, reason, authorize):
    """First activation is pinned to the bridge's durable applied create event.

    Historical activation retries remain historical; the lifecycle service reports
    current state and never reverses a later disable/offboard operation.
    """
    approval = _approval(approval)
    if not callable(authorize):
        _error("onboarding_operator_not_authorized")
    try:
        if type(create_event_id) is not int or create_event_id <= 0:
            raise ValueError()
        if type(link_id) is not int or link_id <= 0:
            raise ValueError()
        anchor_command = UserIdentityCreateRequest(command_ref=create_command_ref,
            user_id=approval.user_id, issuer=approval.issuer, subject=approval.subject,
            approval_ref=approval_reference(approval), reason=reason).command_ref
        request = UserIdentityActivateRequest(command_ref=command_ref,
            user_id=approval.user_id, issuer=approval.issuer, subject=approval.subject,
            approval_ref=approval_reference(approval), reason=reason,
            link_id=link_id, expected_version=1)
    except Exception:
        _error("onboarding_input_invalid")
    _guard(session)

    def checked_authorize(intended, target):
        snapshot, review = _source(session, approval, intended, target)
        _original_create(session, approval, intended, create_command_ref=anchor_command,
                         create_event_id=create_event_id, link_id=link_id)
        return authorize(intended, target, snapshot, review)

    return activate_user_identity_link(session, request, authorize=checked_authorize)
