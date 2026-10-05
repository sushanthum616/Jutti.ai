"""Pure identity create evidence comparison; no provisioning or persistence.

Operator references are audit input only, not verified authority or approval.
Comparison proves no persistence, immutability, successful replay or access grant.
Only create evidence is supported. A future service must handle global command
collisions with other actions before calling this helper. No automatic retry,
current-state lookup, User lookup or lifecycle mutation occurs here.
"""

from collections.abc import Mapping
import hashlib
import json
import re

from app.schemas.user_identity import UserIdentityCreateReceipt, UserIdentityCreateRequest


class UserIdentityCreateEvidenceError(Exception):
    """Code-only rejection without saved data or validation-error disclosure."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _validated_input(operator_ref, request):
    request = UserIdentityCreateRequest.model_validate(request)
    if (
        not isinstance(operator_ref, str) or not 1 <= len(operator_ref) <= 255
        or not operator_ref.strip() or "\x00" in operator_ref
    ):
        raise ValueError("Invalid operator audit reference")
    return operator_ref, request


def _fingerprint(operator_ref, request):
    payload = {
        "version": 1, "kind": "user_identity_create", "action": "create",
        "expected_version": None, "user_id": request.user_id,
        "issuer": request.issuer, "subject": request.subject,
        "operator_ref": operator_ref, "approval_ref": request.approval_ref,
        "reason": request.reason,
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def identity_create_request_fingerprint(operator_ref, request) -> str:
    """Hash exact validated create input; command UUID is a separate lookup key."""
    try:
        operator_ref, request = _validated_input(operator_ref, request)
        return _fingerprint(operator_ref, request)
    except Exception:
        raise UserIdentityCreateEvidenceError("identity_input_invalid") from None


def _saved_evidence(row):
    try:
        if not isinstance(row, Mapping):
            raise ValueError("Event mapping required")
        data = dict(row)
        digest = data.pop("request_fingerprint")
        if "event_id" in data:
            raise ValueError("Unexpected receipt field in event mapping")
        data["event_id"] = data.pop("id")
        receipt = UserIdentityCreateReceipt.model_validate(data)
        original = UserIdentityCreateRequest.model_validate({
            field: getattr(receipt, field)
            for field in UserIdentityCreateRequest.model_fields
        })
        if (
            not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or digest != _fingerprint(receipt.operator_ref, original)
        ):
            raise ValueError("Invalid saved digest")
        return receipt, original, digest
    except Exception:
        raise UserIdentityCreateEvidenceError("identity_evidence_inconsistent") from None


def match_identity_create_evidence(row, operator_ref, request) -> bool:
    """Compare validated historical create evidence without materializing a result."""
    try:
        operator_ref, request = _validated_input(operator_ref, request)
        fingerprint = _fingerprint(operator_ref, request)
    except Exception:
        raise UserIdentityCreateEvidenceError("identity_input_invalid") from None
    receipt, original, digest = _saved_evidence(row)
    return (
        receipt.operator_ref == operator_ref
        and original.command_ref == request.command_ref
        and original.user_id == request.user_id
        and original.issuer == request.issuer
        and original.subject == request.subject
        and original.approval_ref == request.approval_ref
        and original.reason == request.reason
        and digest == fingerprint
    )
