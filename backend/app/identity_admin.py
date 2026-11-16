"""Development-only, local create-disabled or explicit first-activation command.

Authority is the real/effective Linux execution principal plus a private local
policy file that pins one Cognito subject and active manager. The original
development profile is restricted to User 1 and Restaurant 1. The Square demo
profile is restricted to an isolated local demo database and a separate manager.
The file is trusted policy and can be changed by the authorized OS user.
Email is never an association key. Activation requires a separate policy with
the exact link ID and expected version 1. This command does not change User data.
Run with explicit --enrollment, --database-env, audit references and --apply.
"""

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StrictStr
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.schemas.user_identity import UserIdentityActivateRequest, UserIdentityCreateRequest


ISSUER = "https://cognito-idp.us-west-1.amazonaws.com/us-west-1_MIhFfzc4c"
OPERATOR = "local-development:uid:1000:user:sushant10"
MAX_ENROLLMENT_BYTES = 8192
SQUARE_DEMO_DATABASE = re.compile(r"restropilot_square_demo_[0-9a-f]{12}")
SQUARE_DEMO_POLICY_PREFIX = "restropilot-square-demo-identity-"


class EnrollmentError(ValueError):
    """Public, deliberately non-sensitive enrollment failure."""


class Enrollment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    version: StrictInt
    kind: StrictStr
    linux_user: StrictStr
    uid: StrictInt
    user_id: StrictInt
    restaurant_id: StrictInt
    role: StrictStr
    is_active: StrictBool
    region: StrictStr
    pool_id: StrictStr
    client_id: StrictStr
    issuer: StrictStr
    subject: StrictStr
    provider_username: StrictStr
    database_host: StrictStr
    database_port: StrictInt
    database_name: StrictStr


class ActivationEnrollment(Enrollment):
    link_id: StrictInt
    expected_version: StrictInt


def _reject() -> None:
    raise EnrollmentError("Development enrollment validation failed.")


def verify_execution_principal() -> None:
    """Do not derive authority from environment variables or caller input."""
    if sys.platform != "linux" or os.getuid() != 1000 or os.geteuid() != 1000:
        _reject()
    if pwd.getpwuid(1000).pw_name != "sushant10":
        _reject()
    kernel = Path("/proc/sys/kernel/osrelease").read_text().lower()
    release = dict(
        line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    if ("microsoft" not in kernel or release.get("ID", "").strip('"') != "ubuntu"
            or release.get("VERSION_ID", "").strip('"') != "24.04"):
        _reject()


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _reject()
        result[key] = value
    return result


def _validate_policy(policy: Enrollment, *, action="create") -> None:
    if action not in ("create", "activate"):
        _reject()
    if action == "activate":
        if not isinstance(policy, ActivationEnrollment) or policy.expected_version != 1:
            _reject()
    elif isinstance(policy, ActivationEnrollment):
        _reject()
    expected = {
        "version": 1, "linux_user": "sushant10", "uid": 1000,
        "role": "manager", "is_active": True,
        "region": "us-west-1", "pool_id": "us-west-1_MIhFfzc4c",
        "client_id": "4ikd9p4s8fg01ubuhn56dk8870", "issuer": ISSUER,
        "database_host": "127.0.0.1", "database_port": 5432,
    }
    if any(getattr(policy, key) != value for key, value in expected.items()):
        _reject()
    if policy.kind == "restropilot-development-identity-" + action:
        if policy.user_id != 1 or policy.restaurant_id != 1:
            _reject()
        if isinstance(policy, ActivationEnrollment) and policy.link_id != 1:
            _reject()
    elif policy.kind == SQUARE_DEMO_POLICY_PREFIX + action:
        if (not SQUARE_DEMO_DATABASE.fullmatch(policy.database_name)
                or not 1 < policy.user_id <= 2**31 - 1
                or not 1 < policy.restaurant_id <= 2**31 - 1):
            _reject()
        if isinstance(policy, ActivationEnrollment) and policy.link_id <= 1:
            _reject()
    else:
        _reject()

    for value, limit in ((policy.subject, 128), (policy.provider_username, 320),
                         (policy.database_name, 63)):
        if not value.strip() or len(value) > limit or "\x00" in value:
            _reject()
    if any(c.isspace() for c in policy.subject):
        _reject()


def load_enrollment(filename: str, *, action="create") -> Enrollment:
    """Open a private regular file relative to its verified private parent."""
    path = Path(filename)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parent = os.fstat(directory)
        if parent.st_uid != 1000 or stat.S_IMODE(parent.st_mode) != 0o700:
            _reject()
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 1000
                    or stat.S_IMODE(info.st_mode) != 0o600
                    or info.st_size > MAX_ENROLLMENT_BYTES):
                _reject()
            with os.fdopen(fd, "rb", closefd=False) as stream:
                raw = stream.read(MAX_ENROLLMENT_BYTES + 1)
            if len(raw) > MAX_ENROLLMENT_BYTES:
                _reject()
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    if action not in ("create", "activate"):
        _reject()
    schema = ActivationEnrollment if action == "activate" else Enrollment
    policy = schema.model_validate(json.loads(raw, object_pairs_hook=_unique_pairs))
    _validate_policy(policy, action=action)
    return policy


def database_url(filename: str, policy: Enrollment):
    """Explicit dotenv file only; never interpolate inherited environment secrets."""
    if not Path(filename).is_file():
        _reject()
    values = dotenv_values(filename, interpolate=False)
    raw = values.get("DATABASE_URL")
    if not raw:
        _reject()
    url = make_url(raw)
    if (url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
            or url.port != 5432 or url.database != policy.database_name or url.query):
        _reject()
    return url


def verify_provider(policy: Enrollment) -> None:
    result = subprocess.run(
        ["/usr/local/bin/aws", "cognito-idp", "admin-get-user",
         "--region", "us-west-1", "--user-pool-id", "us-west-1_MIhFfzc4c",
         "--username", policy.provider_username,
         "--endpoint-url", "https://cognito-idp.us-west-1.amazonaws.com",
         "--output", "json", "--no-cli-pager"],
        capture_output=True, text=True, timeout=20, check=False, shell=False,
    )
    if result.returncode != 0 or len(result.stdout) > 65536:
        _reject()
    record = json.loads(result.stdout, object_pairs_hook=_unique_pairs)
    subjects = [attribute.get("Value") for attribute in record.get("UserAttributes", [])
                if attribute.get("Name") == "sub"]
    if (subjects != [policy.subject] or record.get("Enabled") is not True
            or record.get("UserStatus") != "CONFIRMED"):
        _reject()


def authorizer(policy: Enrollment, *, action="create"):
    """A fresh principal and locked-target check on every service attempt/replay."""
    def authorize(request, target):
        verify_execution_principal()
        _validate_policy(policy, action=action)
        if action == "create" and isinstance(request, UserIdentityActivateRequest):
            _reject()
        if action == "activate" and (
                not isinstance(request, UserIdentityActivateRequest)
                or request.link_id != policy.link_id
                or request.expected_version != policy.expected_version):
            _reject()
        if (request.user_id != policy.user_id or request.issuer != policy.issuer
                or request.subject != policy.subject
                or target.user_id != policy.user_id
                or target.restaurant_id != policy.restaurant_id
                or target.role != policy.role or target.is_active is not True):
            _reject()
        return OPERATOR
    return authorize


def _create(session, request, *, authorize):
    from app.services.user_identity_provisioning import create_user_identity_link
    return create_user_identity_link(session, request, authorize=authorize)


def _activate(session, request, *, authorize):
    from app.services.user_identity_provisioning import activate_user_identity_link
    return activate_user_identity_link(session, request, authorize=authorize)


def execute(args):
    verify_execution_principal()
    action = getattr(args, "action", "create")
    if action == "create":
        policy = load_enrollment(args.enrollment)
        request_type = UserIdentityCreateRequest
        extra = {}
    elif action == "activate":
        policy = load_enrollment(args.enrollment, action="activate")
        request_type = UserIdentityActivateRequest
        extra = dict(link_id=policy.link_id, expected_version=policy.expected_version)
    else:
        _reject()
    request = request_type(
        command_ref=args.command_ref, user_id=policy.user_id, issuer=policy.issuer,
        subject=policy.subject, approval_ref=args.approval_ref, reason=args.reason,
        **extra,
    )
    url = database_url(args.database_env, policy)
    verify_provider(policy)
    engine = create_engine(url, hide_parameters=True, echo=False,
                           connect_args={"connect_timeout": 3})
    @event.listens_for(engine, "connect")
    def require_local_peer(connection, connection_record):
        if connection.info.hostaddr != "127.0.0.1":
            _reject()
        if (policy.kind == SQUARE_DEMO_POLICY_PREFIX + action
                and connection.info.dbname != policy.database_name):
            _reject()

    try:
        with Session(engine) as session:
            if action == "activate":
                result = _activate(session, request,
                                   authorize=authorizer(policy, action="activate"))
            else:
                result = _create(session, request, authorize=authorizer(policy))
            return result
    finally:
        engine.dispose()


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise EnrollmentError("Explicit enrollment arguments and --apply are required.")


def main(argv=None) -> int:
    parser = _Parser(description=__doc__)
    for name in ("enrollment", "database-env", "command-ref", "approval-ref", "reason"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--action", choices=("create", "activate"), default="create")
    parser.add_argument("--apply", action="store_true", required=True)
    try:
        args = parser.parse_args(argv)
        result = execute(args)
        print(json.dumps({"event_id": result.receipt.event_id,
                          "link_id": result.current.link_id,
                          "outcome": result.receipt.outcome,
                          "state": result.current.state,
                          "version": result.current.lifecycle_version}))
        return 0
    except Exception:
        # Commit failures can be ambiguous: never claim that rollback succeeded.
        print("Development enrollment failed; no success confirmed. "
              "Inspect durable state using the command reference before retrying.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
