"""Offline private onboarding CLI policy, authorization, and execution tests."""
from dataclasses import make_dataclass
from datetime import datetime, timezone
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.engine import make_url

from app import verified_restaurant_onboarding_admin as cli
from app.schemas.restaurant_verification import (
    VerificationSubmissionSnapshot, VerificationReviewRequest, VerificationReviewReceipt,
)
from app.schemas.user_identity import UserIdentityCreateRequest, UserIdentityActivateRequest
from app.services.restaurant_verification import review_fingerprint
from app.services.user_identity_provisioning import IdentityCreateTarget

NOW = datetime(2026, 2, 3, tzinfo=timezone.utc)
REQUEST_ID = uuid4()
SUBMISSION_COMMAND = uuid4()
REVIEW_COMMAND = uuid4()
COMMAND = uuid4()
CREATE_COMMAND = uuid4()


def facts():
    snapshot = VerificationSubmissionSnapshot(
        id=REQUEST_ID, command_ref=SUBMISSION_COMMAND, issuer="https://provider.example.test",
        subject="opaque-subject", submission_fingerprint="a"*64, restaurant_name="Cafe",
        restaurant_address="12 Main St", contact_name="Alice",
        contact_email="alice@example.test", relationship="Owner",
        state="verified_pending_provisioning", version=2, submitted_at=NOW, reviewed_at=NOW)
    review = VerificationReviewRequest(
        command_ref=REVIEW_COMMAND, request_id=REQUEST_ID, expected_version=1,
        decision="verified_pending_provisioning", business_evidence_ref="business:1",
        authority_evidence_ref="authority:1", reason="Evidence reviewed")
    receipt = VerificationReviewReceipt(
        **review.model_dump(), review_id=11, issuer=snapshot.issuer, subject=snapshot.subject,
        submission_fingerprint=snapshot.submission_fingerprint, resulting_version=2,
        reviewer_ref="reviewer:1", occurred_at=NOW)
    return snapshot, receipt


def policy(*, activate=False, **changes):
    snapshot, receipt = facts()
    request = VerificationReviewRequest(**{f:getattr(receipt,f) for f in VerificationReviewRequest.model_fields})
    result = dict(version=1, kind=cli.ACTIVATE_KIND if activate else cli.CREATE_KIND,
        linux_user="sushant10", uid=1000, request_id=str(REQUEST_ID), review_id=11,
        issuer=snapshot.issuer, subject=snapshot.subject,
        submission_fingerprint=snapshot.submission_fingerprint,
        review_fingerprint=review_fingerprint(receipt.reviewer_ref,snapshot,request),
        user_id=7, restaurant_id=8, role="owner", is_active=True,
        database_host="127.0.0.1", database_port=5432, database_name="development",
        command_ref=str(COMMAND), reason="Approved exact association")
    if activate:
        result.update(create_command_ref=str(CREATE_COMMAND), create_event_id=12,
                      link_id=13, expected_version=1)
    result.update(changes)
    return result


def identity_request(*, activate=False, **changes):
    values = dict(command_ref=COMMAND, user_id=7, issuer=facts()[0].issuer,
                  subject=facts()[0].subject, approval_ref="internal:review:11",
                  reason="Approved exact association")
    if activate:
        values.update(link_id=13, expected_version=1)
    values.update(changes)
    return (UserIdentityActivateRequest if activate else UserIdentityCreateRequest)(**values)


def target(**changes):
    return IdentityCreateTarget(**dict(dict(user_id=7,restaurant_id=8,role="owner",is_active=True),**changes))


@pytest.fixture
def enrollment(tmp_path, monkeypatch):
    folder = tmp_path/"private"
    folder.mkdir(mode=0o700)
    path = folder/"verified.json"
    path.write_text(json.dumps(policy()))
    path.chmod(0o600)
    original = os.fstat
    def owned(fd):
        values = list(original(fd))
        values[4] = 1000
        return os.stat_result(values)
    monkeypatch.setattr(cli.os,"fstat",owned)
    return path


def test_exact_frozen_policy_and_action_specific_fields(enrollment):
    loaded = cli.load_enrollment(str(enrollment))
    assert type(loaded) is cli.Enrollment
    assert loaded.user_id == 7 and loaded.restaurant_id == 8
    assert cli._policy(policy(activate=True)).expected_version == 1
    with pytest.raises(Exception):
        loaded.user_id = 1
    with pytest.raises(cli.EnrollmentError):
        cli._policy(loaded.model_copy(update={"user_id":True}))
    with pytest.raises(cli.EnrollmentError):
        cli._policy(policy(create_event_id=12))
    with pytest.raises(cli.EnrollmentError):
        cli._policy(policy(activate=True, kind=cli.CREATE_KIND))


@pytest.mark.parametrize("changes", [
    {"kind":"restropilot-development-identity-create"},
    {"kind":"restropilot-development-identity-activate"},
    {"kind":"restropilot-development-restaurant-verification-review"},
    {"version":True},{"version":2},{"uid":True},{"uid":0},{"linux_user":"someone"},
    {"database_host":"localhost"},{"database_port":0},{"database_port":True},
    {"database_port":65536},{"database_name":"bad name"},{"database_name":""},
    {"issuer":"issuer with space"},{"subject":"bad\tidentity"},{"issuer":"bad\x00identity"},
    {"submission_fingerprint":"A"*64},{"review_fingerprint":"x"*64},
    {"request_id":1},{"command_ref":"f"*32},{"review_id":True},{"review_id":0},
    {"user_id":True},{"restaurant_id":-1},{"role":"admin"},{"is_active":False},
    {"is_active":1},{"reason":" "},{"reason":"r"*501},{"provider_username":"excluded"},
])
def test_reject_other_actions_invalid_principals_and_nonexact_inputs(changes):
    with pytest.raises(cli.EnrollmentError):
        cli._policy(policy(**changes))


@pytest.mark.parametrize("changes", [
    {"expected_version":True},{"expected_version":2},{"expected_version":"1"},
    {"create_event_id":True},{"link_id":0},{"create_command_ref":1},
])
def test_activation_requires_exact_create_evidence_and_first_version(changes):
    with pytest.raises(cli.EnrollmentError):
        cli._policy(policy(activate=True,**changes))


@pytest.mark.parametrize("failure", ["file_mode","parent_mode","symlink","parent_symlink",
    "duplicate","large","owner","directory","nonfinite","relative"])
def test_private_file_and_json_bounds(enrollment, monkeypatch, failure):
    selected = enrollment
    if failure == "file_mode":
        enrollment.chmod(0o644)
    elif failure == "parent_mode":
        enrollment.parent.chmod(0o755)
    elif failure == "symlink":
        selected = enrollment.parent/"link"
        selected.symlink_to(enrollment)
    elif failure == "parent_symlink":
        parent = enrollment.parent.parent/"linked"
        parent.symlink_to(enrollment.parent, target_is_directory=True)
        selected = parent/enrollment.name
    elif failure == "duplicate":
        enrollment.write_text('{"version":1,"version":1}')
    elif failure == "large":
        enrollment.write_bytes(b"x"*(cli.MAX_POLICY_BYTES+1))
    elif failure == "owner":
        real_stat = os.fstat
        def wrong_owner(fd):
            values = list(real_stat(fd)); values[4] = 0
            return os.stat_result(values)
        monkeypatch.setattr(cli.os,"fstat",wrong_owner)
    elif failure == "directory":
        selected = enrollment.parent/"directory"
        selected.mkdir(mode=0o600)
    elif failure == "nonfinite":
        enrollment.write_text('{"version":NaN}')
    else:
        selected = "relative-policy.json"
    with pytest.raises(Exception):
        cli.load_enrollment(str(selected))


@pytest.mark.parametrize("activate", [False,True])
def test_authorizer_rechecks_principal_and_policy_on_every_replay(monkeypatch,activate):
    principal = Mock()
    monkeypatch.setattr(cli,"verify_execution_principal",principal)
    authorize = cli.authorizer(cli._policy(policy(activate=activate)))
    request = identity_request(activate=activate)
    for _ in range(2):
        assert authorize(request,target(),*facts()) == cli.OPERATOR
    assert principal.call_count == 2
    principal.side_effect = RuntimeError("lost authority")
    with pytest.raises(RuntimeError):
        authorize(request,target(),*facts())


@pytest.mark.parametrize("field,value", [
    ("command_ref",uuid4()),("reason","different"),("user_id",1),
    ("issuer","other"),("subject","other")])
def test_authorizer_pins_identity_command(monkeypatch,field,value):
    monkeypatch.setattr(cli,"verify_execution_principal",lambda:None)
    with pytest.raises(cli.EnrollmentError):
        cli.authorizer(cli._policy(policy()))(identity_request(**{field:value}),target(),*facts())


@pytest.mark.parametrize("changes", [
    dict(user_id=True),dict(user_id=1),dict(restaurant_id=True),dict(restaurant_id=1),
    dict(role="manager"),dict(is_active=False),dict(is_active=1)])
def test_authorizer_pins_current_user_target(monkeypatch,changes):
    monkeypatch.setattr(cli,"verify_execution_principal",lambda:None)
    with pytest.raises(cli.EnrollmentError):
        cli.authorizer(cli._policy(policy()))(identity_request(),target(**changes),*facts())


@pytest.mark.parametrize("change", ["request_id","identity","fingerprint","state","review_id",
    "review_reason","reviewer","review_time","request_type","link","version"])
def test_authorizer_pins_reviewed_submission_and_action(monkeypatch,change):
    monkeypatch.setattr(cli,"verify_execution_principal",lambda:None)
    snapshot, receipt = facts()
    command = identity_request(activate=True)
    if change == "request_id":
        snapshot=snapshot.model_copy(update={"id":uuid4()})
    elif change == "identity":
        snapshot=snapshot.model_copy(update={"subject":"other"})
    elif change == "fingerprint":
        snapshot=snapshot.model_copy(update={"submission_fingerprint":"b"*64})
    elif change == "state":
        snapshot=snapshot.model_copy(update={"state":"rejected"})
    elif change == "review_id":
        receipt=receipt.model_copy(update={"review_id":99})
    elif change == "review_reason":
        receipt=receipt.model_copy(update={"reason":"changed"})
    elif change == "reviewer":
        receipt=receipt.model_copy(update={"reviewer_ref":"another"})
    elif change == "review_time":
        receipt=receipt.model_copy(update={"occurred_at":NOW.replace(year=2025)})
    elif change == "request_type":
        command=identity_request()
    elif change == "link":
        command=identity_request(activate=True,link_id=99)
    else:
        command=identity_request(activate=True,expected_version=2)
    with pytest.raises(cli.EnrollmentError):
        cli.authorizer(cli._policy(policy(activate=True)))(command,target(),snapshot,receipt)


def test_create_authorizer_rejects_activation_subclass(monkeypatch):
    monkeypatch.setattr(cli,"verify_execution_principal",lambda:None)
    with pytest.raises(cli.EnrollmentError):
        cli.authorizer(cli._policy(policy()))(identity_request(activate=True),target(),*facts())


@pytest.mark.parametrize("failure", [
    None,"host","port","database","PGHOSTADDR","PGSERVICE","PGSERVICEFILE","PGOPTIONS",
    "peer","principal","apply","bridge","registration"])
@pytest.mark.parametrize("activate", [False,True])
def test_execute_pins_connection_and_delegates_owned_transaction(enrollment,monkeypatch,failure,activate):
    enrollment.write_text(json.dumps(policy(activate=activate)))
    for key in ("PGHOSTADDR","PGSERVICE","PGSERVICEFILE","PGOPTIONS"):
        monkeypatch.delenv(key,raising=False)
    principal=Mock()
    monkeypatch.setattr(cli,"verify_execution_principal",principal)
    if failure=="principal":
        principal.side_effect=RuntimeError("principal")
    if failure and failure.startswith("PG"):
        monkeypatch.setenv(failure,"untrusted")
    host="remote.example.test" if failure=="host" else "127.0.0.1"
    port=5433 if failure=="port" else 5432
    database="other" if failure=="database" else "development"
    monkeypatch.setattr(cli,"selected_database_url",lambda _:make_url(
        f"postgresql+psycopg://unused:unused@{host}:{port}/{database}"))
    engine=SimpleNamespace(dispose=Mock())
    build=Mock(return_value=engine)
    monkeypatch.setattr(cli,"create_engine",build)
    listeners=[]
    def register(selected,name):
        assert selected is engine and name=="connect"
        if failure=="registration":
            raise RuntimeError("registration failure")
        def save(callback):
            listeners.append(callback)
            return callback
        return save
    monkeypatch.setattr(cli.event,"listens_for",register)
    class FakeSession:
        def __init__(self,selected):
            assert selected is engine
        def __enter__(self):
            peer="203.0.113.1" if failure=="peer" else "127.0.0.1"
            listeners[0](SimpleNamespace(info=SimpleNamespace(hostaddr=peer)),None)
            return self
        def __exit__(self,*args):
            pass
        def commit(self):
            pytest.fail("CLI must not commit around owned bridge")
        def rollback(self):
            pytest.fail("CLI must not rollback around owned bridge")
    monkeypatch.setattr(cli,"Session",FakeSession)
    approval_fields=("request_id","review_id","issuer","subject","submission_fingerprint",
                     "review_fingerprint","user_id","restaurant_id","role","is_active")
    approval=make_dataclass("VerifiedRestaurantApproval",[(f,object) for f in approval_fields],frozen=True)
    create=Mock(return_value="create result")
    activate_call=Mock(return_value="activate result")
    if failure=="bridge":
        create.side_effect=activate_call.side_effect=RuntimeError("ambiguous commit")
    bridge=SimpleNamespace(VerifiedRestaurantApproval=approval,
                           create_verified_identity=create,activate_verified_identity=activate_call)
    def late_import(name):
        assert name=="app.services.verified_restaurant_onboarding"
        return bridge
    monkeypatch.setattr(cli,"import_module",late_import)
    args=SimpleNamespace(enrollment=str(enrollment),database_env="/private/db.env",apply=failure!="apply")
    chosen=activate_call if activate else create
    if failure:
        with pytest.raises(Exception):
            cli.execute(args)
        if failure!="bridge":
            chosen.assert_not_called()
    else:
        assert cli.execute(args)==("activate result" if activate else "create result")
        call=chosen.call_args
        assert call.args[1].request_id==REQUEST_ID
        assert call.args[1].user_id==7 and call.args[1].restaurant_id==8
        assert call.kwargs["command_ref"]==COMMAND
        assert call.kwargs["reason"]==policy()["reason"]
        assert callable(call.kwargs["authorize"])
        if activate:
            assert call.kwargs["create_command_ref"]==CREATE_COMMAND
            assert call.kwargs["create_event_id"]==12 and call.kwargs["link_id"]==13
        build.assert_called_once()
        assert build.call_args.kwargs==dict(hide_parameters=True,echo=False,connect_args={"connect_timeout":3})
    if failure in (None,"peer","bridge","registration"):
        engine.dispose.assert_called_once_with()
    else:
        build.assert_not_called()


def test_main_requires_explicit_apply_and_sanitizes_output(monkeypatch,capsys):
    run=Mock(side_effect=RuntimeError("secret /private/path"))
    monkeypatch.setattr(cli,"execute",run)
    assert cli.main([])==1
    run.assert_not_called()
    argv=["--enrollment","/private/policy","--database-env","/private/db","--apply"]
    assert cli.main(argv)==1
    captured=capsys.readouterr()
    assert "no success confirmed" in captured.err
    assert "secret" not in captured.err and "/private/" not in captured.err
    assert not captured.out
    run.side_effect=None
    run.return_value=SimpleNamespace(
        receipt=SimpleNamespace(event_id=12,private_secret="excluded"),
        current=SimpleNamespace(link_id=13,state="disabled",lifecycle_version=1))
    assert cli.main(argv)==0
    assert json.loads(capsys.readouterr().out)==dict(event_id=12,link_id=13,state="disabled",version=1)

def test_existing_runners_reject_new_verified_enrollment(enrollment):
    from app.identity_admin import load_enrollment as old_identity_loader
    from app.restaurant_verification_admin import load_review_enrollment
    for loader in (old_identity_loader,load_review_enrollment):
        with pytest.raises(Exception):
            loader(str(enrollment))


def test_activation_policy_requires_all_create_evidence():
    original = policy(activate=True)
    for field in ("create_command_ref","create_event_id","link_id","expected_version"):
        incomplete = dict(original)
        incomplete.pop(field)
        with pytest.raises(cli.EnrollmentError):
            cli._policy(incomplete)


def test_create_policy_cannot_adopt_activation_even_with_forged_model_instance():
    forged = cli.Enrollment.model_construct(**policy(activate=True))
    with pytest.raises(cli.EnrollmentError):
        cli._policy(forged)
