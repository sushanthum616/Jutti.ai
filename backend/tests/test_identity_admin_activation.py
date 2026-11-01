"""Offline first-activation runner checks: no database, AWS, or network."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import identity_admin as admin
from app.schemas.user_identity import UserIdentityActivateRequest, UserIdentityCreateRequest
from test_identity_admin import (cli_args, forbid_external_calls, policy_data,
                                 principal, private_file)


@pytest.fixture
def activation_data(policy_data):
    return policy_data | dict(kind="restropilot-development-identity-activate",
                              link_id=1, expected_version=1)


@pytest.fixture
def activation_policy(activation_data):
    return admin.ActivationEnrollment.model_validate(activation_data)


@pytest.fixture
def activation_file(private_file, activation_data):
    private_file.write_text(json.dumps(activation_data))
    return private_file


def activation_request(policy):
    return UserIdentityActivateRequest(command_ref=uuid4(), user_id=1,
        issuer=policy.issuer, subject=policy.subject, link_id=1, expected_version=1,
        approval_ref="local-approval", reason="development activation test")


def target():
    return SimpleNamespace(user_id=1, restaurant_id=1, role="manager", is_active=True)


def test_activation_requires_explicit_action_and_separate_policy(
        activation_file, activation_policy, private_file, policy_data):
    assert admin.load_enrollment(str(activation_file), action="activate") == activation_policy
    with pytest.raises(Exception):
        admin.load_enrollment(str(activation_file))
    private_file.write_text(json.dumps(policy_data))
    with pytest.raises(Exception):
        admin.load_enrollment(str(private_file), action="activate")
    for action in (None, "disable", ""):
        with pytest.raises(admin.EnrollmentError):
            admin.load_enrollment(str(private_file), action=action)


@pytest.mark.parametrize("field,value", [
    ("kind", "restropilot-development-identity-create"), ("kind", None),
    ("link_id", 2), ("link_id", True), ("link_id", "1"),
    ("expected_version", 2), ("expected_version", True),
    ("expected_version", "1"), ("unknown", "field"),
    ("user_id", 2), ("restaurant_id", 2), ("role", "admin"),
    ("is_active", False), ("uid", 0), ("linux_user", "other"),
    ("client_id", "other"), ("pool_id", "other"), ("issuer", "other"),
    ("database_host", "localhost"), ("database_port", 5433),
])
def test_activation_policy_is_strict_and_pinned(activation_file, activation_data, field, value):
    activation_data[field] = value
    activation_file.write_text(json.dumps(activation_data))
    with pytest.raises(Exception):
        admin.load_enrollment(str(activation_file), action="activate")


@pytest.mark.parametrize("field", ["kind", "link_id", "expected_version"])
def test_activation_policy_fields_required(activation_file, activation_data, field):
    del activation_data[field]
    activation_file.write_text(json.dumps(activation_data))
    with pytest.raises(Exception):
        admin.load_enrollment(str(activation_file), action="activate")


@pytest.mark.parametrize("part,mode", [("file", 0o644), ("parent", 0o755)])
def test_activation_reuses_private_file_guards(activation_file, part, mode):
    (activation_file if part == "file" else activation_file.parent).chmod(mode)
    with pytest.raises(admin.EnrollmentError):
        admin.load_enrollment(str(activation_file), action="activate")


def test_activation_authority_checked_on_every_attempt(activation_policy, principal, monkeypatch):
    monkeypatch.setenv("USER", "root")
    monkeypatch.setenv("ACTOR", "environment-is-not-authority")
    authorize = admin.authorizer(activation_policy, action="activate")
    request = activation_request(activation_policy)
    assert authorize(request, target()) == admin.OPERATOR
    assert authorize(request, target()) == admin.OPERATOR
    for field, value in [("link_id", 2), ("expected_version", 2), ("user_id", 2),
                         ("issuer", "wrong"), ("subject", "wrong")]:
        with pytest.raises(admin.EnrollmentError):
            authorize(request.model_copy(update={field: value}), target())
    create = UserIdentityCreateRequest(**request.model_dump(exclude={"link_id", "expected_version"}))
    with pytest.raises(admin.EnrollmentError):
        authorize(create, target())
    for field, value in [("user_id", 2), ("restaurant_id", 2),
                         ("role", "admin"), ("is_active", False)]:
        with pytest.raises(admin.EnrollmentError):
            authorize(request, SimpleNamespace(**(vars(target()) | {field: value})))
    with pytest.raises(admin.EnrollmentError):
        admin.authorizer(activation_policy)(request, target())
    create_policy = admin.Enrollment.model_validate(
        activation_policy.model_dump(exclude={"link_id", "expected_version"}) |
        {"kind": "restropilot-development-identity-create"})
    with pytest.raises(admin.EnrollmentError):
        admin.authorizer(create_policy, action="activate")(request, target())
    with pytest.raises(admin.EnrollmentError):
        admin.authorizer(create_policy)(request, target())
    monkeypatch.setattr(admin.os, "geteuid", lambda: 0)
    with pytest.raises(admin.EnrollmentError):
        authorize(request, target())


def test_action_defaults_to_create_and_activation_is_explicit(monkeypatch, capsys):
    seen = []
    result = SimpleNamespace(receipt=SimpleNamespace(event_id=10, outcome="applied"),
        current=SimpleNamespace(link_id=1, state="active", lifecycle_version=2))
    def execute(args):
        seen.append(args.action)
        return result
    monkeypatch.setattr(admin, "execute", execute)
    assert admin.main(cli_args()) == 0
    assert admin.main(cli_args() + ["--action", "activate"]) == 0
    assert seen == ["create", "activate"]
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == dict(
        event_id=10, link_id=1, outcome="applied", state="active", version=2)
    assert admin.main(cli_args() + ["--action", "disable"]) == 1
    assert seen == ["create", "activate"]


@pytest.mark.parametrize("peer", ["127.0.0.1", "192.0.2.10"])
def test_explicit_activation_uses_fresh_service_session(
        activation_policy, principal, monkeypatch, peer):
    calls = []
    def load(filename, *, action):
        assert action == "activate"
        return activation_policy
    monkeypatch.setattr(admin, "load_enrollment", load)
    monkeypatch.setattr(admin, "database_url", lambda filename, policy: "validated-url")
    monkeypatch.setattr(admin, "verify_provider", lambda policy: calls.append("provider"))
    engine = SimpleNamespace(dispose=lambda: calls.append("dispose"))
    monkeypatch.setattr(admin, "create_engine", lambda *args, **kwargs: engine)
    listeners = []
    def listens_for(bind, name):
        assert bind is engine and name == "connect"
        def register(callback):
            listeners.append(callback)
            return callback
        return register
    monkeypatch.setattr(admin.event, "listens_for", listens_for)
    class FreshSession:
        # Service owns transaction boundaries. No commit/rollback/connection APIs.
        def __init__(self, bind):
            assert bind is engine
        def __enter__(self):
            calls.append("session")
            return self
        def __exit__(self, *exc):
            calls.append("close")
    monkeypatch.setattr(admin, "Session", FreshSession)
    result = object()
    def activate(session, request, *, authorize):
        assert isinstance(session, FreshSession)
        assert isinstance(request, UserIdentityActivateRequest)
        assert request.link_id == request.expected_version == 1
        listeners[0](SimpleNamespace(info=SimpleNamespace(hostaddr=peer)), None)
        assert authorize(request, target()) == admin.OPERATOR
        calls.append("activate")
        return result
    monkeypatch.setattr(admin, "_activate", activate)
    def forbidden_create(*args, **kwargs):
        raise AssertionError("Activation called create")
    monkeypatch.setattr(admin, "_create", forbidden_create)
    args = SimpleNamespace(action="activate", enrollment="explicit.json", database_env="explicit.env",
        command_ref=str(uuid4()), approval_ref="local-approval", reason="development activation test")
    if peer == "127.0.0.1":
        assert admin.execute(args) is result
        assert calls == ["provider", "session", "activate", "close", "dispose"]
    else:
        with pytest.raises(admin.EnrollmentError):
            admin.execute(args)
        assert calls == ["provider", "session", "close", "dispose"]


def test_failed_activation_is_sanitized(monkeypatch, capsys):
    def failure(args):
        assert args.action == "activate"
        raise RuntimeError("private-subject password private@example.invalid")
    monkeypatch.setattr(admin, "execute", failure)
    assert admin.main(cli_args() + ["--action", "activate"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no success confirmed" in captured.err
    assert "private" not in captured.err and "password" not in captured.err
    assert "Traceback" not in captured.err and "rollback" not in captured.err
