"""Owned, internal create-disabled and explicit activation transactions.

The required authorizer is independently trusted application composition, not a
request field or a proof merely because it is callable. It receives immutable
locked User facts, must verify the exact external identity/approved local scope,
and returns the independently established operator audit reference. No default
policy exists. Roles alone never establish identity-administration authority.

Compatible lifecycle writers must use command -> User -> link locking.
Creation never changes an existing link. Explicit activation changes only its
state/version/timestamp; neither operation changes User or operational data.
"""
from dataclasses import dataclass
from datetime import datetime
import re

from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.repositories.user_identity_provisioning import (
    activate_identity_link, get_identity_command, get_identity_history, insert_identity_event,
    insert_identity_link, lock_identity_claims, lock_identity_command,
    lock_identity_user,
)
from app.schemas.user_identity import (
    UserIdentityCreateRequest, UserIdentityCreateReceipt, UserIdentityCreateResult,
    UserIdentitySnapshot, UserIdentityActivateRequest, UserIdentityActivateReceipt,
    UserIdentityActivateResult,
)
from app.services.user_identity_create import (
    identity_create_request_fingerprint, match_identity_create_evidence,
)

from app.services.user_identity_activation_evidence import (
    identity_activate_request_fingerprint, match_identity_activate_evidence,
)


class UserIdentityProvisioningError(Exception):
    """Code-only failure; uncertain commit requires retrying the same command."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class IdentityCreateTarget:
    user_id: int
    restaurant_id: int
    role: str
    is_active: bool


def _error(code):
    raise UserIdentityProvisioningError(code) from None


def _request(value, schema=UserIdentityCreateRequest):
    # Preserve extras introduced through model_copy/model_construct too.
    if isinstance(value, schema):
        raw = dict(vars(value))
        raw.update(value.__pydantic_extra__ or {})
    elif isinstance(value, dict):
        raw = dict(value)
    else:
        _error("identity_input_invalid")
    try:
        return schema.model_validate(raw)
    except Exception:
        _error("identity_input_invalid")


def _target(row, user_id):
    if row is None:
        _error("identity_target_not_eligible")
    try:
        if (type(row["id"]) is not int or row["id"] != user_id
                or type(row["restaurant_id"]) is not int or row["restaurant_id"] <= 0
                or type(row["is_active"]) is not bool
                or type(row["role"]) is not str or not row["role"].strip()
                or len(row["role"]) > 50 or "\x00" in row["role"]):
            raise ValueError()
        return IdentityCreateTarget(row["id"], row["restaurant_id"], row["role"], row["is_active"])
    except Exception:
        _error("identity_state_inconsistent")


def _snapshot(link, target, request):
    try:
        if any(not isinstance(link[k], datetime) for k in ("created_at", "updated_at")):
            raise ValueError()
        snapshot = UserIdentitySnapshot(
            link_id=link["id"], user_id=link["user_id"], issuer=link["issuer"],
            subject=link["subject"], state=link["state"],
            lifecycle_version=link["lifecycle_version"], user_is_active=target.is_active,
            created_at=link["created_at"], updated_at=link["updated_at"],
        )
        if (snapshot.user_id != request.user_id or snapshot.issuer != request.issuer
                or snapshot.subject != request.subject):
            raise ValueError()
        return snapshot
    except Exception:
        _error("identity_state_inconsistent")


def _receipt(row):
    try:
        data = dict(row)
        data.pop("request_fingerprint")
        data["event_id"] = data.pop("id")
        if not isinstance(data["occurred_at"], datetime):
            raise ValueError()
        return UserIdentityCreateReceipt.model_validate(data)
    except Exception:
        _error("identity_evidence_inconsistent")


def _validate_history(rows, snapshot):
    """Check committed history/state agreement; execute no lifecycle action.

    Create and activation fingerprints use their canonical helpers. Future disable/
    offboard writers own their action-specific hashes; those records are checked
    structurally rather than assigning them an invented hash contract.
    """
    version = state = None
    if not rows:
        _error("identity_evidence_inconsistent")
    for row in rows:
        try:
            if (row["link_id"] != snapshot.link_id or row["user_id"] != snapshot.user_id
                    or row["issuer"] != snapshot.issuer or row["subject"] != snapshot.subject
                    or not isinstance(row["occurred_at"], datetime)
                    or row["occurred_at"].utcoffset() is None
                    or type(row["previous_user_is_active"]) is not bool
                    or type(row["resulting_user_is_active"]) is not bool):
                raise ValueError()
            if row["action"] == "create":
                original = UserIdentityCreateRequest.model_validate({
                    key: row[key] for key in UserIdentityCreateRequest.model_fields})
                if not match_identity_create_evidence(row, row["operator_ref"], original):
                    raise ValueError()
                _receipt(row)
                if row["outcome"] == "applied":
                    if version is not None:
                        raise ValueError()
                elif (version is None or row["previous_version"] != version
                      or row["previous_state"] != state):
                    raise ValueError()
            else:
                # Existing DDL also checks these shapes. Recheck loaded facts
                # before reporting current state alongside a historical receipt.
                action, outcome = row["action"], row["outcome"]
                if action == "activate":
                    original = UserIdentityActivateRequest.model_validate({
                        key: row[key] for key in UserIdentityActivateRequest.model_fields})
                    if not match_identity_activate_evidence(row, row["operator_ref"], original):
                        raise ValueError()
                previous_active, active = row["previous_user_is_active"], row["resulting_user_is_active"]
                after = row["resulting_state"]
                if (version is None or action not in {"activate", "disable", "offboard"}
                        or row["expected_version"] != version
                        or row["previous_version"] != version or row["previous_state"] != state
                        or not isinstance(row["request_fingerprint"], str)
                        or re.fullmatch(r"[0-9a-f]{64}", row["request_fingerprint"]) is None):
                    raise ValueError()
                for key, limit in (("operator_ref", 255), ("approval_ref", 255), ("reason", 500)):
                    value = row[key]
                    if type(value) is not str or not value.strip() or len(value) > limit or "\x00" in value:
                        raise ValueError()
                if outcome == "applied":
                    valid = (
                        action == "activate" and state == "disabled" and after == "active" and previous_active and active
                        or action == "disable" and state == "active" and after == "disabled" and active == previous_active
                        or action == "offboard" and after == "disabled" and not active and (state == "active" or previous_active)
                    )
                    if not valid or row["resulting_version"] != version + 1:
                        raise ValueError()
                elif outcome == "no_change":
                    desired = (action == "activate" and state == "active" and active
                               or action == "disable" and state == "disabled"
                               or action == "offboard" and state == "disabled" and not active)
                    if (not desired or after != state or row["resulting_version"] != version
                            or active != previous_active):
                        raise ValueError()
                else:
                    raise ValueError()
            version, state = row["resulting_version"], row["resulting_state"]
        except UserIdentityProvisioningError:
            raise
        except Exception:
            _error("identity_evidence_inconsistent")
    if version != snapshot.lifecycle_version or state != snapshot.state:
        _error("identity_state_inconsistent")


def _execute(session, request, authorize):
    lock_identity_command(session, request.command_ref)
    target = _target(lock_identity_user(session, request.user_id), request.user_id)
    try:
        operator_ref = authorize(request, target)
        fingerprint = identity_create_request_fingerprint(operator_ref, request)
    except Exception:
        _error("identity_operator_not_authorized")
    saved = get_identity_command(session, request.command_ref)
    if saved is not None:
        if saved["action"] != "create":
            _error("identity_command_conflict")
        try:
            matched = match_identity_create_evidence(saved, operator_ref, request)
        except Exception:
            _error("identity_evidence_inconsistent")
        if not matched:
            _error("identity_command_conflict")
    links = lock_identity_claims(session, request.user_id, request.issuer, request.subject)
    if links and (len(links) != 1 or links[0]["user_id"] != request.user_id
                  or links[0]["issuer"] != request.issuer or links[0]["subject"] != request.subject):
        _error("identity_link_conflict")
    if saved is not None:
        if not links:
            _error("identity_state_inconsistent")
        snapshot = _snapshot(links[0], target, request)
        _validate_history(get_identity_history(session, snapshot.link_id), snapshot)
        try:
            return UserIdentityCreateResult(receipt=_receipt(saved), current=snapshot)
        except UserIdentityProvisioningError:
            raise
        except Exception:
            _error("identity_evidence_inconsistent")
    previous_version = previous_state = None
    if links:
        link = links[0]
        snapshot = _snapshot(link, target, request)
        _validate_history(get_identity_history(session, snapshot.link_id), snapshot)
        previous_version, previous_state = snapshot.lifecycle_version, snapshot.state
        outcome = "no_change"
    else:
        link = insert_identity_link(session, user_id=request.user_id, issuer=request.issuer,
                                    subject=request.subject, state="disabled", lifecycle_version=1)
        snapshot = _snapshot(link, target, request)
        outcome = "applied"
    row = insert_identity_event(
        session, link_id=snapshot.link_id, user_id=request.user_id,
        issuer=request.issuer, subject=request.subject, command_ref=request.command_ref,
        action="create", outcome=outcome, expected_version=None,
        previous_version=previous_version, previous_state=previous_state,
        resulting_version=snapshot.lifecycle_version, resulting_state=snapshot.state,
        previous_user_is_active=target.is_active, resulting_user_is_active=target.is_active,
        operator_ref=operator_ref, approval_ref=request.approval_ref, reason=request.reason,
        request_fingerprint=fingerprint,
    )
    try:
        if not match_identity_create_evidence(row, operator_ref, request):
            raise ValueError()
        return UserIdentityCreateResult(receipt=_receipt(row), current=snapshot)
    except UserIdentityProvisioningError:
        raise
    except Exception:
        _error("identity_evidence_inconsistent")


def _owned_identity_transaction(session, action):
    """Shared transaction ownership only; no lifecycle business logic here."""
    try:
        if (not isinstance(session, Session) or session.in_transaction()
                or session.new or session.dirty or session.deleted):
            _error("fresh_session_required")
        bind = session.get_bind()
        if not isinstance(bind, Engine):
            _error("engine_bound_session_required")
        if bind.dialect.name != "postgresql":
            _error("postgresql_required")
    except UserIdentityProvisioningError:
        raise
    except Exception:
        _error("fresh_session_required")
    try:
        session.begin()
        connection = session.connection()
        if (connection.connection.driver_connection.autocommit
                or connection.get_isolation_level() != "READ COMMITTED"):
            _error("read_committed_transaction_required")
        result = action()
    except BaseException as error:
        try:
            session.rollback()
        except Exception:
            _error("identity_database_error")
        if isinstance(error, UserIdentityProvisioningError):
            raise
        if isinstance(error, DBAPIError):
            state = getattr(error.orig, "sqlstate", None)
            constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if (state in {"40001", "40P01", "55P03"} or state == "23505" and constraint in {
                    "uq_user_identity_links_identity", "uq_user_identity_links_user",
                    "uq_user_identity_events_command"}):
                _error("identity_transaction_retry_required")
            _error("identity_database_error")
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        _error("identity_database_error")
    try:
        session.commit()
    except BaseException:
        try:
            session.rollback()
        except Exception:
            pass
        _error("identity_commit_outcome_unknown")
    return result


def create_user_identity_link(session: Session, request, *, authorize):
    """Create disabled v1 + audit atomically; no implicit activation or retry."""
    request = _request(request)
    if not callable(authorize):
        _error("identity_operator_not_authorized")
    return _owned_identity_transaction(session, lambda: _execute(session, request, authorize))


def _activation_receipt(row):
    try:
        data = dict(row)
        data.pop("request_fingerprint")
        data["event_id"] = data.pop("id")
        if not isinstance(data["occurred_at"], datetime):
            raise ValueError()
        return UserIdentityActivateReceipt.model_validate(data)
    except Exception:
        _error("identity_evidence_inconsistent")


def _execute_activation(session, request, authorize):
    lock_identity_command(session, request.command_ref)
    target = _target(lock_identity_user(session, request.user_id), request.user_id)
    try:
        operator_ref = authorize(request, target)
        fingerprint = identity_activate_request_fingerprint(operator_ref, request)
    except Exception:
        _error("identity_operator_not_authorized")
    # Required independently of the administrative policy, including old retries.
    if not target.is_active:
        _error("identity_target_not_eligible")
    saved = get_identity_command(session, request.command_ref)
    if saved is not None:
        if saved["action"] != "activate":
            _error("identity_command_conflict")
        try:
            matches = match_identity_activate_evidence(saved, operator_ref, request)
        except Exception:
            _error("identity_evidence_inconsistent")
        if not matches:
            _error("identity_command_conflict")
    links = lock_identity_claims(session, request.user_id, request.issuer, request.subject)
    if not links:
        _error("identity_link_not_found")
    if (len(links) != 1 or links[0]["id"] != request.link_id
            or links[0]["user_id"] != request.user_id or links[0]["issuer"] != request.issuer
            or links[0]["subject"] != request.subject):
        _error("identity_link_conflict")
    snapshot = _snapshot(links[0], target, request)
    _validate_history(get_identity_history(session, snapshot.link_id), snapshot)
    if saved is not None:
        # Historical receipt is not a new activation or a current access grant.
        try:
            return UserIdentityActivateResult(receipt=_activation_receipt(saved), current=snapshot)
        except UserIdentityProvisioningError:
            raise
        except Exception:
            _error("identity_evidence_inconsistent")
    if request.expected_version != snapshot.lifecycle_version:
        _error("identity_version_conflict")
    previous = snapshot
    outcome = "no_change"
    if snapshot.state == "disabled":
        changed = activate_identity_link(session, snapshot.link_id, snapshot.lifecycle_version)
        if changed is None:
            _error("identity_state_inconsistent")
        snapshot = _snapshot(changed, target, request)
        if snapshot.state != "active" or snapshot.lifecycle_version != previous.lifecycle_version + 1:
            _error("identity_state_inconsistent")
        outcome = "applied"
    row = insert_identity_event(
        session, link_id=request.link_id, user_id=request.user_id,
        issuer=request.issuer, subject=request.subject, command_ref=request.command_ref,
        action="activate", outcome=outcome, expected_version=request.expected_version,
        previous_version=previous.lifecycle_version, previous_state=previous.state,
        resulting_version=snapshot.lifecycle_version, resulting_state=snapshot.state,
        previous_user_is_active=True, resulting_user_is_active=True,
        operator_ref=operator_ref, approval_ref=request.approval_ref, reason=request.reason,
        request_fingerprint=fingerprint,
    )
    try:
        if not match_identity_activate_evidence(row, operator_ref, request):
            raise ValueError()
        return UserIdentityActivateResult(receipt=_activation_receipt(row), current=snapshot)
    except UserIdentityProvisioningError:
        raise
    except Exception:
        _error("identity_evidence_inconsistent")


def activate_user_identity_link(session: Session, request, *, authorize):
    """Activate an existing exact link with expected-version and durable replay.

    This never creates/remaps a link or changes User, role, membership or stock.
    Same-command recovery reauthorizes and returns the historical receipt plus
    current state; it never reverses a newer disable/offboard decision.
    """
    request = _request(request, UserIdentityActivateRequest)
    if not callable(authorize):
        _error("identity_operator_not_authorized")
    return _owned_identity_transaction(session, lambda: _execute_activation(session, request, authorize))
