"""Second-manager enrollment policy and runner checks without AWS or PostgreSQL."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app import identity_admin as admin
from app.schemas.user_identity import UserIdentityActivateRequest, UserIdentityCreateRequest
from test_identity_admin import forbid_external_calls, policy_data, principal, private_file


DEMO_DATABASE = "restropilot_square_demo_0123456789ab"


@pytest.fixture(params=["create", "activate"])
def enrollment(request, policy_data):
    action = request.param
    data = policy_data | {
        "kind": f"restropilot-square-demo-identity-{action}",
        "user_id": 2,
        "restaurant_id": 3,
        "database_name": DEMO_DATABASE,
    }
    if action == "activate":
        data |= {"link_id": 5, "expected_version": 1}
    return action, data


def test_square_demo_policy_is_scoped(private_file, enrollment):
    action, data = enrollment
    private_file.write_text(json.dumps(data))
    assert admin.load_enrollment(str(private_file), action=action).model_dump() == data
    other_action = "activate" if action == "create" else "create"
    with pytest.raises((admin.EnrollmentError, ValidationError)):
        admin.load_enrollment(str(private_file), action=other_action)

    invalid_fields = [
        ("user_id", 1), ("user_id", True), ("user_id", 2**31),
        ("restaurant_id", 0), ("restaurant_id", "3"),
        ("database_name", "restropilot"), ("database_name", DEMO_DATABASE + "\n"),
        ("database_name", "restropilot_square_demo_0123456789AB"),
        ("kind", "unknown-identity-policy"),
        ("kind", f"restropilot-square-demo-identity-{other_action}"),
        ("kind", f"restropilot-development-identity-{action}"),
    ]
    if action == "activate":
        invalid_fields += [("link_id", 1), ("expected_version", 2)]
    for field, value in invalid_fields:
        private_file.write_text(json.dumps(data | {field: value}))
        with pytest.raises((admin.EnrollmentError, ValidationError)):
            admin.load_enrollment(str(private_file), action=action)


def test_square_demo_needs_exact_database_url(private_file, enrollment, tmp_path):
    action, data = enrollment
    private_file.write_text(json.dumps(data))
    policy = admin.load_enrollment(str(private_file), action=action)
    database_env = tmp_path / "database.env"
    for suffix in ("restropilot", DEMO_DATABASE + "?host=remote"):
        database_env.write_text(
            "DATABASE_URL=postgresql+psycopg://example@127.0.0.1:5432/" + suffix
        )
        with pytest.raises(admin.EnrollmentError):
            admin.database_url(str(database_env), policy)


@pytest.mark.parametrize("peer,dbname", [
    ("127.0.0.1", DEMO_DATABASE),
    ("192.0.2.10", DEMO_DATABASE),
    ("127.0.0.1", "restropilot"),
])
def test_square_demo_runner_checks_actual_database_and_target(
        private_file, enrollment, tmp_path, principal, monkeypatch, peer, dbname):
    action, data = enrollment
    private_file.write_text(json.dumps(data))
    database_env = tmp_path / "database.env"
    database_env.write_text(
        f"DATABASE_URL=postgresql+psycopg://example@127.0.0.1:5432/{DEMO_DATABASE}"
    )

    calls = []
    listeners = []
    monkeypatch.setattr(admin, "verify_provider", lambda policy: calls.append("provider"))
    engine = SimpleNamespace(dispose=lambda: calls.append("dispose"))

    def create_engine(url, **kwargs):
        assert calls == ["provider"]
        assert url.database == DEMO_DATABASE
        return engine

    def listens_for(bind, name):
        assert bind is engine and name == "connect"
        return listeners.append

    class FreshSession:
        def __init__(self, bind):
            assert bind is engine

        def __enter__(self):
            calls.append("session")
            return self

        def __exit__(self, *exc):
            calls.append("close")

    monkeypatch.setattr(admin, "create_engine", create_engine)
    monkeypatch.setattr(admin.event, "listens_for", listens_for)
    monkeypatch.setattr(admin, "Session", FreshSession)
    result = object()

    def service(session, request, *, authorize):
        assert isinstance(session, FreshSession)
        listeners[0](SimpleNamespace(info=SimpleNamespace(hostaddr=peer, dbname=dbname)), None)
        target = SimpleNamespace(user_id=2, restaurant_id=3, role="manager", is_active=True)
        request_type = UserIdentityActivateRequest if action == "activate" else UserIdentityCreateRequest
        assert type(request) is request_type
        assert request.subject == data["subject"]
        assert authorize(request, target) == admin.OPERATOR
        assert authorize(request, target) == admin.OPERATOR

        for field, value in [
            ("user_id", 1), ("restaurant_id", 1), ("role", "owner"), ("is_active", False)
        ]:
            with pytest.raises(admin.EnrollmentError):
                authorize(request, SimpleNamespace(**(vars(target) | {field: value})))
        substituted_request = [("issuer", "other"), ("subject", "other"), ("user_id", 1)]
        if action == "activate":
            assert request.link_id == 5 and request.expected_version == 1
            substituted_request += [("link_id", 7), ("expected_version", 2)]
        for field, value in substituted_request:
            with pytest.raises(admin.EnrollmentError):
                authorize(request.model_copy(update={field: value}), target)
        calls.append(action)
        return result

    def unexpected_service(*args, **kwargs):
        pytest.fail("Enrollment dispatched to the wrong service")

    monkeypatch.setattr(admin, "_create", service if action == "create" else unexpected_service)
    monkeypatch.setattr(admin, "_activate", service if action == "activate" else unexpected_service)
    args = SimpleNamespace(
        action=action, enrollment=str(private_file), database_env=str(database_env),
        command_ref=uuid4(), approval_ref="local-approval", reason="isolated Square demo test",
    )
    if peer == "127.0.0.1" and dbname == DEMO_DATABASE:
        assert admin.execute(args) is result
        assert calls == ["provider", "session", action, "close", "dispose"]
    else:
        with pytest.raises(admin.EnrollmentError):
            admin.execute(args)
        assert calls == ["provider", "session", "close", "dispose"]
