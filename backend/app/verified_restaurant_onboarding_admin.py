"""Private local bridge from reviewed verification facts to existing User identity.

This separate action policy does not establish fresh provider confirmation,
approve reviews, create Users/restaurants, or alter the User 1 enrollment runner.
"""
import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import stat
import sys
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, field_validator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.dev_auth import selected_database_url
from app.identity_admin import verify_execution_principal
from app.schemas.restaurant_verification import VerificationSubmissionSnapshot, VerificationReviewReceipt, VerificationReviewRequest
from app.schemas.user_identity import UserIdentityCreateRequest, UserIdentityActivateRequest

CREATE_KIND = "restropilot-development-verified-identity-create"
ACTIVATE_KIND = "restropilot-development-verified-identity-activate"
OPERATOR = "local-development:uid:1000:user:sushant10"
MAX_POLICY_BYTES = 16 * 1024
PositiveInt = Annotated[StrictInt, Field(gt=0)]


class EnrollmentError(ValueError):
    """Fixed public policy failure."""


def _reject():
    raise EnrollmentError("Development verified enrollment validation failed.") from None


class Enrollment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")
    version: StrictInt
    kind: StrictStr
    linux_user: StrictStr
    uid: StrictInt
    request_id: UUID
    review_id: PositiveInt
    issuer: Annotated[StrictStr, Field(min_length=1, max_length=512)]
    subject: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    submission_fingerprint: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
    review_fingerprint: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
    user_id: PositiveInt
    restaurant_id: PositiveInt
    role: Literal["owner", "manager"]
    is_active: StrictBool
    database_host: StrictStr
    database_port: Annotated[StrictInt, Field(ge=1, le=65535)]
    database_name: Annotated[StrictStr, Field(min_length=1, max_length=63)]
    command_ref: UUID
    reason: Annotated[StrictStr, Field(min_length=1, max_length=500)]

    @field_validator("request_id", "command_ref", "create_command_ref", check_fields=False, mode="before")
    @classmethod
    def explicit_uuid(cls, value):
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            try:
                result = UUID(value)
                if str(result) == value.lower():
                    return result
            except ValueError:
                pass
        _reject()

    @field_validator("issuer", "subject", "database_name")
    @classmethod
    def exact_text(cls, value):
        if "\x00" in value or any(c.isspace() for c in value):
            _reject()
        return value

    @field_validator("reason")
    @classmethod
    def audit_text(cls, value):
        if not value.strip() or "\x00" in value:
            _reject()
        return value


class ActivationEnrollment(Enrollment):
    create_command_ref: UUID
    create_event_id: PositiveInt
    link_id: PositiveInt
    expected_version: Annotated[StrictInt, Field(ge=1, le=1)]


def _policy(value):
    try:
        if isinstance(value, Enrollment):
            raw = dict(vars(value))
            raw.update(value.__pydantic_extra__ or {})
        elif type(value) is dict:
            raw = value
        else:
            _reject()
        kind = raw.get("kind")
        schema = {CREATE_KIND: Enrollment, ACTIVATE_KIND: ActivationEnrollment}.get(kind)
        if schema is None:
            _reject()
        policy = schema.model_validate(raw)
        if (policy.version != 1 or policy.linux_user != "sushant10" or policy.uid != 1000
                or policy.database_host != "127.0.0.1" or policy.is_active is not True):
            _reject()
        return policy
    except Exception:
        _reject()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _reject()
        result[key] = value
    return result


def load_enrollment(filename):
    path = Path(filename)
    if not path.is_absolute():
        _reject()
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parent = os.fstat(directory)
        if parent.st_uid != 1000 or stat.S_IMODE(parent.st_mode) != 0o700:
            _reject()
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 1000
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > MAX_POLICY_BYTES):
                _reject()
            with os.fdopen(fd, "rb", closefd=False) as stream:
                body = stream.read(MAX_POLICY_BYTES + 1)
            if len(body) > MAX_POLICY_BYTES:
                _reject()
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    try:
        return _policy(json.loads(body, object_pairs_hook=_unique, parse_constant=lambda _: _reject()))
    except Exception:
        _reject()


def authorizer(policy):
    policy = _policy(policy)

    def authorize(request, target, submission_snapshot, review_receipt):
        verify_execution_principal()
        checked = _policy(policy)
        action = "activate" if checked.kind == ACTIVATE_KIND else "create"
        expected_type = UserIdentityActivateRequest if action == "activate" else UserIdentityCreateRequest
        if type(request) is not expected_type:
            _reject()
        # Revalidate immutable representations, including bypassed model_copy values.
        request = expected_type.model_validate(dict(vars(request)))
        snapshot = VerificationSubmissionSnapshot.model_validate(dict(vars(submission_snapshot)))
        receipt = VerificationReviewReceipt.model_validate(dict(vars(review_receipt)))
        if (request.command_ref != checked.command_ref or request.reason != checked.reason
                or request.user_id != checked.user_id or request.issuer != checked.issuer
                or request.subject != checked.subject
                or type(target.user_id) is not int or target.user_id != checked.user_id
                or type(target.restaurant_id) is not int or target.restaurant_id != checked.restaurant_id
                or type(target.role) is not str or target.role != checked.role
                or target.is_active is not True):
            _reject()
        if action == "activate" and (request.link_id != checked.link_id
                                     or request.expected_version != checked.expected_version):
            _reject()
        if (snapshot.id != checked.request_id or snapshot.issuer != checked.issuer
                or snapshot.subject != checked.subject
                or snapshot.submission_fingerprint != checked.submission_fingerprint
                or snapshot.state != "verified_pending_provisioning" or snapshot.version != 2
                or receipt.review_id != checked.review_id or receipt.request_id != checked.request_id
                or receipt.issuer != checked.issuer or receipt.subject != checked.subject
                or receipt.submission_fingerprint != checked.submission_fingerprint
                or receipt.decision != "verified_pending_provisioning"
                or receipt.expected_version != 1 or receipt.resulting_version != 2
                or receipt.occurred_at != snapshot.reviewed_at):
            _reject()
        from app.services.restaurant_verification import review_fingerprint
        original = VerificationReviewRequest.model_validate({
            field: getattr(receipt, field) for field in VerificationReviewRequest.model_fields})
        if review_fingerprint(receipt.reviewer_ref, snapshot, original) != checked.review_fingerprint:
            _reject()
        return OPERATOR

    return authorize


def _bridge():
    # Keep database service assembly out of policy loading and offline callers.
    return import_module("app.services.verified_restaurant_onboarding")


def execute(args):
    verify_execution_principal()
    if getattr(args, "apply", None) is not True:
        _reject()
    policy = load_enrollment(args.enrollment)
    if any(os.environ.get(key) for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS")):
        _reject()
    url = selected_database_url(args.database_env)
    if (url.host != policy.database_host or url.port != policy.database_port
            or url.database != policy.database_name):
        _reject()
    bridge = _bridge()
    fields = ("request_id", "review_id", "issuer", "subject", "submission_fingerprint",
              "review_fingerprint", "user_id", "restaurant_id", "role", "is_active")
    approval = bridge.VerifiedRestaurantApproval(**{field: getattr(policy, field) for field in fields})
    engine = create_engine(url, hide_parameters=True, echo=False, connect_args={"connect_timeout": 3})
    try:
        @event.listens_for(engine, "connect")
        def local_peer(connection, connection_record):
            if connection.info.hostaddr != "127.0.0.1":
                _reject()

        with Session(engine) as session:
            options = dict(command_ref=policy.command_ref, reason=policy.reason, authorize=authorizer(policy))
            if policy.kind == ACTIVATE_KIND:
                options.update(create_command_ref=policy.create_command_ref,
                               create_event_id=policy.create_event_id, link_id=policy.link_id)
                return bridge.activate_verified_identity(session, approval, **options)
            return bridge.create_verified_identity(session, approval, **options)
    finally:
        engine.dispose()


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        _reject()


def main(argv=None):
    parser = _Parser(description=__doc__)
    parser.add_argument("--enrollment", required=True)
    parser.add_argument("--database-env", required=True)
    parser.add_argument("--apply", required=True, action="store_true")
    try:
        result = execute(parser.parse_args(argv))
        print(json.dumps(dict(event_id=result.receipt.event_id, link_id=result.current.link_id,
                              state=result.current.state, version=result.current.lifecycle_version)))
        return 0
    except Exception:
        print("Development verified enrollment failed; no success confirmed. Inspect durable "
              "evidence using the original command reference before retrying.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
