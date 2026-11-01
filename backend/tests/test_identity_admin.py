"""Offline checks: no PostgreSQL, AWS, or network access is required."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import identity_admin as admin
from app.schemas.user_identity import UserIdentityCreateRequest


@pytest.fixture(autouse=True)
def forbid_external_calls(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline test attempted an external call")
    monkeypatch.setattr(admin.subprocess, "run", forbidden)
    monkeypatch.setattr(admin, "create_engine", forbidden)


@pytest.fixture
def policy_data():
    return dict(version=1, kind="restropilot-development-identity-create",
                linux_user="sushant10", uid=1000, user_id=1, restaurant_id=1,
                role="manager", is_active=True, region="us-west-1",
                pool_id="us-west-1_MIhFfzc4c", client_id="4ikd9p4s8fg01ubuhn56dk8870",
                issuer=admin.ISSUER, subject="opaque-test-subject",
                provider_username="opaque-test-provider-name", database_host="127.0.0.1",
                database_port=5432, database_name="test_development")


@pytest.fixture
def policy(policy_data):
    return admin.Enrollment.model_validate(policy_data)


@pytest.fixture
def private_file(tmp_path, monkeypatch, policy_data):
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    filename = directory / "enrollment.json"
    filename.write_text(json.dumps(policy_data))
    filename.chmod(0o600)
    original = os.fstat
    def owned(fd):
        value = original(fd)
        return SimpleNamespace(st_uid=1000, st_mode=value.st_mode, st_size=value.st_size)
    monkeypatch.setattr(admin.os, "fstat", owned)
    return filename


def test_private_policy_loads(private_file, policy):
    assert admin.load_enrollment(str(private_file)) == policy


@pytest.mark.parametrize("field,value", [
    ("user_id", 2), ("restaurant_id", 2), ("role", "admin"), ("is_active", False),
    ("uid", 0), ("linux_user", "root"), ("region", "us-east-1"),
    ("pool_id", "other"), ("client_id", "other"), ("issuer", "https://other"),
    ("database_host", "localhost"), ("database_port", 5433), ("kind", "production"),
    ("version", 2), ("subject", " "), ("subject", "x" * 129),
    ("provider_username", "x" * 321), ("database_name", ""),
    ("uid", True), ("is_active", 1), ("unexpected", "field"),
])
def test_policy_tampering_rejected(private_file, policy_data, field, value):
    policy_data[field] = value
    private_file.write_text(json.dumps(policy_data))
    with pytest.raises(Exception):
        admin.load_enrollment(str(private_file))


@pytest.mark.parametrize("raw", ['{"version":1,"version":1}', '{broken', 'x' * 8193])
def test_bad_json_rejected(private_file, raw):
    private_file.write_text(raw)
    with pytest.raises(Exception):
        admin.load_enrollment(str(private_file))


@pytest.mark.parametrize("target,mode", [("file", 0o644), ("parent", 0o755)])
def test_private_modes_required(private_file, target, mode):
    (private_file if target == "file" else private_file.parent).chmod(mode)
    with pytest.raises(admin.EnrollmentError):
        admin.load_enrollment(str(private_file))


def test_wrong_owner_rejected(private_file, monkeypatch):
    original = admin.os.fstat
    def other_owner(fd):
        value = original(fd)
        return SimpleNamespace(st_uid=2000, st_mode=value.st_mode, st_size=value.st_size)
    monkeypatch.setattr(admin.os, "fstat", other_owner)
    with pytest.raises(admin.EnrollmentError):
        admin.load_enrollment(str(private_file))


def test_symlinks_rejected(private_file, tmp_path):
    link = private_file.parent / "link"
    link.symlink_to(private_file)
    with pytest.raises(OSError):
        admin.load_enrollment(str(link))
    directory_link = tmp_path / "directory-link"
    directory_link.symlink_to(private_file.parent)
    with pytest.raises(OSError):
        admin.load_enrollment(str(directory_link / private_file.name))


@pytest.fixture
def principal(monkeypatch):
    monkeypatch.setattr(admin.sys, "platform", "linux")
    monkeypatch.setattr(admin.os, "getuid", lambda: 1000)
    monkeypatch.setattr(admin.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(admin.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_name="sushant10"))
    original = Path.read_text
    def read(path, *args, **kwargs):
        if str(path) == "/proc/sys/kernel/osrelease":
            return "6.6.87.2-microsoft-standard-WSL2"
        if str(path) == "/etc/os-release":
            return 'ID=ubuntu\nVERSION_ID="24.04"\n'
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", read)


def test_principal_checks_os_not_environment(principal, monkeypatch):
    monkeypatch.setenv("USER", "root")
    monkeypatch.setenv("WSL_DISTRO_NAME", "fake")
    admin.verify_execution_principal()


@pytest.mark.parametrize("attribute", ["getuid", "geteuid"])
def test_real_and_effective_uid_required(principal, monkeypatch, attribute):
    monkeypatch.setattr(admin.os, attribute, lambda: 0)
    with pytest.raises(admin.EnrollmentError):
        admin.verify_execution_principal()


def test_principal_name_required(principal, monkeypatch):
    monkeypatch.setattr(admin.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_name="other"))
    with pytest.raises(admin.EnrollmentError):
        admin.verify_execution_principal()


@pytest.mark.parametrize("kernel,release", [("linux", 'ID=ubuntu\nVERSION_ID="24.04"'),
    ("microsoft", 'ID=ubuntu\nVERSION_ID="22.04"'),
    ("microsoft", 'ID=debian\nVERSION_ID="24.04"')])
def test_wsl_ubuntu_release_required(principal, monkeypatch, kernel, release):
    monkeypatch.setattr(Path, "read_text", lambda p: kernel if "kernel" in str(p) else release)
    with pytest.raises(admin.EnrollmentError):
        admin.verify_execution_principal()


@pytest.mark.parametrize("url", ["postgresql://u:p@127.0.0.1:5432/test_development",
    "postgresql+psycopg://u:p@localhost:5432/test_development",
    "postgresql+psycopg://u:p@127.0.0.1:5433/test_development",
    "postgresql+psycopg://u:p@127.0.0.1:5432/production",
    "postgresql+psycopg://u:p@127.0.0.1:5432/test_development?host=remote"])
def test_wrong_database_urls_rejected(tmp_path, policy, url):
    filename = tmp_path / "database.env"
    filename.write_text("DATABASE_URL=" + url)
    with pytest.raises(admin.EnrollmentError):
        admin.database_url(str(filename), policy)


def test_database_env_never_falls_back_or_interpolates(tmp_path, policy, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@127.0.0.1:5432/test_development")
    filename = tmp_path / "database.env"
    filename.write_text("OTHER=unused")
    with pytest.raises(admin.EnrollmentError):
        admin.database_url(str(filename), policy)
    filename.write_text("DATABASE_URL=${DATABASE_URL}")
    with pytest.raises(Exception):
        admin.database_url(str(filename), policy)
    filename.write_text("DATABASE_URL=postgresql+psycopg://u:p@127.0.0.1:5432/test_development")
    assert admin.database_url(str(filename), policy).database == policy.database_name


def provider_record(policy):
    return dict(Enabled=True, UserStatus="CONFIRMED",
                UserAttributes=[dict(Name="sub", Value=policy.subject)])


def mock_provider(monkeypatch, record, returncode=0):
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=returncode, stdout=json.dumps(record), stderr="private-error")
    monkeypatch.setattr(admin.subprocess, "run", run)
    return calls


def test_provider_fixed_command(policy, monkeypatch):
    calls = mock_provider(monkeypatch, provider_record(policy))
    admin.verify_provider(policy)
    command, kwargs = calls[0]
    assert command[0] == "/usr/local/bin/aws"
    assert command[command.index("--username") + 1] == policy.provider_username
    assert command[command.index("--endpoint-url") + 1] == "https://cognito-idp.us-west-1.amazonaws.com"
    assert kwargs == dict(capture_output=True, text=True, timeout=20, check=False, shell=False)
    assert "--no-verify-ssl" not in command


@pytest.mark.parametrize("change", ["sub", "disabled", "status", "duplicate", "failed"])
def test_provider_identity_and_status_required(policy, monkeypatch, change):
    record = provider_record(policy)
    if change == "sub": record["UserAttributes"][0]["Value"] = "wrong"
    if change == "disabled": record["Enabled"] = False
    if change == "status": record["UserStatus"] = "UNCONFIRMED"
    if change == "duplicate": record["UserAttributes"] *= 2
    mock_provider(monkeypatch, record, returncode=1 if change == "failed" else 0)
    with pytest.raises(admin.EnrollmentError):
        admin.verify_provider(policy)


def test_authorizer_checks_each_attempt(policy, monkeypatch):
    calls = []
    monkeypatch.setattr(admin, "verify_execution_principal", lambda: calls.append("principal"))
    authorize = admin.authorizer(policy)
    request = UserIdentityCreateRequest(command_ref=uuid4(), user_id=1, issuer=policy.issuer,
        subject=policy.subject, approval_ref="local-approval", reason="development test")
    target = SimpleNamespace(user_id=1, restaurant_id=1, role="manager", is_active=True)
    assert authorize(request, target) == admin.OPERATOR
    assert authorize(request, target) == admin.OPERATOR
    assert calls == ["principal", "principal"]
    for field, value in [("user_id", 2), ("restaurant_id", 2), ("role", "admin"), ("is_active", False)]:
        changed = vars(target) | {field: value}
        with pytest.raises(admin.EnrollmentError):
            authorize(request, SimpleNamespace(**changed))
    for field, value in [("user_id", 2), ("issuer", "https://wrong"), ("subject", "wrong")]:
        with pytest.raises(admin.EnrollmentError):
            authorize(request.model_copy(update={field: value}), target)
    monkeypatch.setattr(admin, "verify_execution_principal", lambda: admin._reject())
    with pytest.raises(admin.EnrollmentError):
        authorize(request, target)


def cli_args():
    return ["--enrollment", "explicit.json", "--database-env", "explicit.env",
            "--command-ref", str(uuid4()), "--approval-ref", "local-approval",
            "--reason", "development test", "--apply"]


def test_apply_required_and_errors_sanitized(monkeypatch, capsys):
    def sensitive_failure(args):
        raise RuntimeError("secret-password subject-private private@example.invalid")
    monkeypatch.setattr(admin, "execute", sensitive_failure)
    assert admin.main(cli_args()[:-1]) == 1
    assert admin.main(cli_args()) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no success confirmed" in captured.err
    assert "secret" not in captured.err and "subject-private" not in captured.err
    assert "Traceback" not in captured.err and "rollback" not in captured.err


def test_success_output_contains_only_receipt_ids_and_state(monkeypatch, capsys):
    result = SimpleNamespace(receipt=SimpleNamespace(event_id=10, outcome="applied"),
        current=SimpleNamespace(link_id=12, state="disabled", lifecycle_version=1))
    monkeypatch.setattr(admin, "execute", lambda args: result)
    assert admin.main(cli_args()) == 0
    assert json.loads(capsys.readouterr().out) == dict(event_id=10, link_id=12,
        outcome="applied", state="disabled", version=1)


@pytest.mark.parametrize("peer", ["127.0.0.1", "192.0.2.10"])
def test_execute_preserves_fresh_session_checks_peer_and_disposes(
        policy, principal, monkeypatch, peer):
    calls = []
    monkeypatch.setattr(admin, "load_enrollment", lambda filename: policy)
    monkeypatch.setattr(admin, "database_url", lambda filename, enrollment: "validated-url")
    monkeypatch.setattr(admin, "verify_provider", lambda enrollment: calls.append("provider"))
    engine = SimpleNamespace(dispose=lambda: calls.append("dispose"))
    def make_engine(url, **kwargs):
        assert calls == ["provider"]
        assert url == "validated-url"
        assert kwargs == dict(hide_parameters=True, echo=False, connect_args={"connect_timeout": 3})
        return engine
    monkeypatch.setattr(admin, "create_engine", make_engine)
    listeners = []
    def listens_for(target, event_name):
        assert target is engine and event_name == "connect"
        def register(callback):
            listeners.append(callback)
            return callback
        return register
    monkeypatch.setattr(admin.event, "listens_for", listens_for)
    class FreshSession:
        # No connection(), commit(), or rollback(): the service owns transactions.
        def __init__(self, bind):
            assert bind is engine
        def __enter__(self):
            calls.append("session")
            return self
        def __exit__(self, *exc):
            calls.append("close")
    monkeypatch.setattr(admin, "Session", FreshSession)
    result = object()
    def create(session, request, *, authorize):
        assert isinstance(session, FreshSession)
        listeners[0](SimpleNamespace(info=SimpleNamespace(hostaddr=peer)), None)
        target = SimpleNamespace(user_id=1, restaurant_id=1, role="manager", is_active=True)
        assert authorize(request, target) == admin.OPERATOR
        calls.append("create")
        return result
    monkeypatch.setattr(admin, "_create", create)
    args = SimpleNamespace(enrollment="explicit.json", database_env="explicit.env",
                           command_ref=str(uuid4()), approval_ref="local-approval",
                           reason="development test")
    if peer == "127.0.0.1":
        assert admin.execute(args) is result
        assert calls == ["provider", "session", "create", "close", "dispose"]
    else:
        with pytest.raises(admin.EnrollmentError):
            admin.execute(args)
        assert calls == ["provider", "session", "close", "dispose"]


def test_provider_failure_never_constructs_engine(policy, principal, monkeypatch):
    monkeypatch.setattr(admin, "load_enrollment", lambda filename: policy)
    monkeypatch.setattr(admin, "database_url", lambda filename, enrollment: "validated-url")
    monkeypatch.setattr(admin, "verify_provider", lambda enrollment: admin._reject())
    args = SimpleNamespace(enrollment="explicit.json", database_env="explicit.env",
                           command_ref=str(uuid4()), approval_ref="local-approval",
                           reason="development test")
    with pytest.raises(admin.EnrollmentError):
        admin.execute(args)
