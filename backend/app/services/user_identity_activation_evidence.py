"""Pure activation evidence validation and comparison; no persistence or authority.

Operator and approval references are exact audit text, not verified authority.
Comparison proves no persistence, freshness, successful replay or current grant.
Callers must handle global command collisions across actions. This helper
performs no database lookup, provisioning, lifecycle mutation or automatic retry.
"""

from collections.abc import Mapping
import hashlib
import json
import re

from app.schemas.user_identity import UserIdentityActivateReceipt, UserIdentityActivateRequest


class UserIdentityActivateEvidenceError(Exception):
    """Code-only rejection without saved data or validation-error disclosure."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _validated_input(operator_ref, request):
    if isinstance(request, UserIdentityActivateRequest):
        # Revalidate raw attributes: model_dump would silently drop injected extras.
        raw = dict(vars(request))
        extras = request.__pydantic_extra__
        if extras:
            raw.update(extras)
        request = raw
    request = UserIdentityActivateRequest.model_validate(request)
    if (
        not isinstance(operator_ref, str) or not 1 <= len(operator_ref) <= 255
        or not operator_ref.strip() or "\x00" in operator_ref
    ):
        raise ValueError("Invalid operator audit reference")
    return operator_ref, request


def _fingerprint(operator_ref, request):
    payload = {
        "version": 1, "kind": "user_identity_activate", "action": "activate",
        "link_id": request.link_id, "expected_version": request.expected_version,
        "user_id": request.user_id,
        "issuer": request.issuer, "subject": request.subject,
        "operator_ref": operator_ref, "approval_ref": request.approval_ref,
        "reason": request.reason,
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def identity_activate_request_fingerprint(operator_ref, request) -> str:
    """Hash exact validated activation input; command UUID is a separate lookup key."""
    try:
        operator_ref, request = _validated_input(operator_ref, request)
        return _fingerprint(operator_ref, request)
    except Exception:
        raise UserIdentityActivateEvidenceError("identity_input_invalid") from None


def _saved_evidence(row):
    try:
        if not isinstance(row, Mapping):
            raise ValueError("Event mapping required")
        data = dict(row)
        digest = data.pop("request_fingerprint")
        if "event_id" in data:
            raise ValueError("Unexpected receipt field in event mapping")
        data["event_id"] = data.pop("id")
        receipt = UserIdentityActivateReceipt.model_validate(data)
        original = UserIdentityActivateRequest.model_validate({
            field: getattr(receipt, field)
            for field in UserIdentityActivateRequest.model_fields
        })
        if (
            not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or digest != _fingerprint(receipt.operator_ref, original)
        ):
            raise ValueError("Invalid saved digest")
        return receipt, original, digest
    except Exception:
        raise UserIdentityActivateEvidenceError("identity_evidence_inconsistent") from None


def match_identity_activate_evidence(row, operator_ref, request) -> bool:
    """Compare validated historical activation evidence without materializing a result."""
    try:
        operator_ref, request = _validated_input(operator_ref, request)
        fingerprint = _fingerprint(operator_ref, request)
    except Exception:
        raise UserIdentityActivateEvidenceError("identity_input_invalid") from None
    receipt, original, digest = _saved_evidence(row)
    return (
        receipt.operator_ref == operator_ref
        and original.command_ref == request.command_ref
        and original.link_id == request.link_id
        and original.expected_version == request.expected_version
        and original.user_id == request.user_id
        and original.issuer == request.issuer
        and original.subject == request.subject
        and original.approval_ref == request.approval_ref
        and original.reason == request.reason
        and digest == fingerprint
    )
