"""Read-only inspection and private output tests without DB or network access."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app import verified_restaurant_onboarding_inspect as cli
from app.models import User, UserIdentityLink
from app.services import restaurant_verification as verification
from app.services.user_identity_create import identity_create_request_fingerprint
from app.schemas.user_identity import UserIdentityCreateRequest
from test_restaurant_verification_service import stored, review, STAMP
from test_current_user_api import no_network_or_database

USER = dict(id=7, restaurant_id=8, name="Synthetic user", email="synthetic@example.test",
            role="owner", is_active=True, created_at=STAMP)
RESTAURANT = dict(id=8, name="Synthetic restaurant", currency="USD",
                  timezone="America/Los_Angeles", created_at=STAMP)


def data(*, pending=False):
    request = stored() if pending else stored(state="verified_pending_provisioning",version=2,reviewed_at=STAMP)
    snapshot = verification._snapshot(request)
    command = review()
    review_row = None if pending else dict(
        id=11, **command.model_dump(), issuer=snapshot.issuer, subject=snapshot.subject,
        submission_fingerprint=snapshot.submission_fingerprint, resulting_version=2,
        reviewer_ref="reviewer:1", occurred_at=STAMP,
        review_fingerprint=verification.review_fingerprint("reviewer:1",snapshot,command))
    return [request,review_row,dict(USER),dict(RESTAURANT),[],[]]


class Results:
    def __init__(self, value):
        self.value=value
    def mappings(self):
        return self
    def one_or_none(self):
        return self.value
    def all(self):
        return self.value


def fake_records(values):
    statements=[]
    class Fake:
        def execute(self,statement):
            statements.append(statement)
            return Results(values.pop(0))
    return Fake(),statements


def test_collect_validated_review_claims_target_and_no_authorization():
    session, statements = fake_records(data())
    result=cli._collect(session,stored()["id"],7)
    assert result["observations_only"] is True
    assert result["request"]["contact_email"]=="applicant@example.test"
    assert result["review"]["review_id"]==11
    assert len(result["review"]["review_fingerprint"])==64
    assert result["user"]["id"]==7 and result["restaurant"]["id"]==8
    assert result["identity_links"]==result["identity_events"]==result["create_event_anchors"]==[]
    assert "kind" in result and "command_ref" not in result
    compiled=[statement.compile(dialect=postgresql.dialect()) for statement in statements]
    assert all(str(query).startswith("SELECT") for query in compiled)
    assert compiled[0].params["id_1"]==stored()["id"]
    assert compiled[2].params["id_1"]==7
    assert compiled[3].params["id_1"]==8
    for query in compiled[4:]:
        assert query.params["user_id_1"]==7
        assert query.params["issuer_1"]==stored()["issuer"]
        assert query.params["subject_1"]==stored()["subject"]
        assert 201 in query.params.values()
        assert " OR " in str(query)
        assert "FOR UPDATE" not in str(query)


def test_pending_inspection_retains_claims_without_creating_a_review():
    session,_=fake_records(data(pending=True))
    result=cli._collect(session,stored()["id"],7)
    assert result["review"] is None
    assert result["request"]["state"]=="pending_review"


@pytest.mark.parametrize("failure",["request_missing","request_id","request_fingerprint",
    "review_missing","review_fingerprint","target_missing","target_id","restaurant_missing",
    "restaurant_mismatch","unrelated_link","unrelated_event","overlimit","combined_limit"])
def test_missing_mismatched_or_excessive_observations_rejected(failure):
    values=data()
    if failure=="request_missing":
        values[0]=None
    elif failure=="request_id":
        values[0]["id"]=uuid4()
    elif failure=="request_fingerprint":
        values[0]["submission_fingerprint"]="0"*64
    elif failure=="review_missing":
        values[1]=None
    elif failure=="review_fingerprint":
        values[1]["review_fingerprint"]="0"*64
    elif failure=="target_missing":
        values[2]=None
    elif failure=="target_id":
        values[2]["id"]=1
    elif failure=="restaurant_missing":
        values[3]=None
    elif failure=="restaurant_mismatch":
        values[3]["id"]=99
    elif failure in ("unrelated_link","unrelated_event"):
        values[4 if failure=="unrelated_link" else 5]=[
            dict(id=1,user_id=99,issuer="other",subject="other")]
    elif failure=="overlimit":
        values[4]=[dict(id=1,user_id=7,issuer="other",subject="other")]*201
    else:
        values[4]=[dict(id=1,user_id=7,issuer="other",subject="other")]*100
        values[5]=[dict(id=1,user_id=7,issuer="other",subject="other",action="create",outcome="no_change")]*101
    session,_=fake_records(values)
    with pytest.raises(Exception):
        cli._collect(session,stored()["id"],7)


def create_event():
    identity=stored()
    request=UserIdentityCreateRequest(command_ref=uuid4(),user_id=7,issuer=identity["issuer"],
        subject=identity["subject"],approval_ref="observed:approval",reason="Observed create")
    return dict(id=12,link_id=13,**request.model_dump(),action="create",outcome="applied",
        expected_version=None,previous_version=None,resulting_version=1,previous_state=None,
        resulting_state="disabled",previous_user_is_active=True,resulting_user_is_active=True,
        operator_ref="operator:1",request_fingerprint=identity_create_request_fingerprint("operator:1",request),
        occurred_at=STAMP)


def test_exact_applied_create_anchor_retains_original_command_and_evidence():
    values=data()
    event=create_event()
    values[5]=[event]
    session,_=fake_records(values)
    result=cli._collect(session,stored()["id"],7)
    anchor,=result["create_event_anchors"]
    assert anchor==dict(create_event_id=12,create_command_ref=str(event["command_ref"]),
        link_id=13,approval_ref=event["approval_ref"],request_fingerprint=event["request_fingerprint"])
    assert result["identity_events"][0]["command_ref"]==str(event["command_ref"])


def test_invalid_create_evidence_is_never_presented_as_an_anchor():
    values=data()
    values[5]=[{**create_event(),"request_fingerprint":"0"*64}]
    session,_=fake_records(values)
    with pytest.raises(Exception):
        cli._collect(session,stored()["id"],7)


@pytest.mark.parametrize("value",[None,True,1,b"00000000-0000-0000-0000-000000000001","f"*32])
def test_request_id_rejects_noncanonical_values(value):
    with pytest.raises(cli.InspectionError):
        cli._request_id(value)


@pytest.mark.parametrize("value",[None,True,0,-1,2147483648,"7",7.0])
def test_internal_user_id_requires_positive_32bit_integer(value):
    with pytest.raises(cli.InspectionError):
        cli._user_id(value)


@pytest.mark.parametrize("failure",["transaction","pending","sqlite","overridden","alternate"])
def test_guard_rejects_borrowed_dirty_or_inconsistently_bound_session(failure):
    engine=create_engine("sqlite://" if failure=="sqlite" else
        "postgresql+psycopg://unused:unused@127.0.0.1:1/unconnected")
    other=create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unconnected")
    session=Session(engine)
    if failure=="transaction":
        session.begin()
    elif failure=="pending":
        session.add(User())
    elif failure=="overridden":
        session.get_bind=Mock(return_value=engine)
    elif failure=="alternate":
        session.bind_mapper(UserIdentityLink,other)
    session.rollback=Mock()
    try:
        with pytest.raises(cli.InspectionError):
            cli.inspect_records(session,request_id=stored()["id"],user_id=7)
        session.rollback.assert_not_called()
    finally:
        Session.close(session)
        engine.dispose()
        other.dispose()


@pytest.mark.parametrize("failure",[None,"connection","settings","collect"])
def test_owned_snapshot_is_read_only_repeatable_and_always_rolled_back(monkeypatch,failure):
    engine=create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unconnected")
    session=Session(engine)
    session.connection=Mock(side_effect=RuntimeError("private") if failure=="connection" else None)
    session.execute=Mock(side_effect=RuntimeError("private") if failure=="settings" else None)
    session.rollback=Mock()
    collect=Mock(return_value={"observations_only":True},
                 side_effect=RuntimeError("private") if failure=="collect" else None)
    monkeypatch.setattr(cli,"_collect",collect)
    session.commit=Mock(side_effect=AssertionError("must not commit"))
    try:
        if failure:
            with pytest.raises(RuntimeError):
                cli.inspect_records(session,request_id=stored()["id"],user_id=7)
        else:
            assert cli.inspect_records(session,request_id=stored()["id"],user_id=7)=={"observations_only":True}
            session.connection.assert_called_once_with(execution_options={"isolation_level":"REPEATABLE READ"})
            assert [str(call.args[0]) for call in session.execute.call_args_list]==[
                "SET TRANSACTION READ ONLY","SET LOCAL statement_timeout = '5s'",
                "SET LOCAL lock_timeout = '1s'"]
        session.rollback.assert_called_once_with()
        session.commit.assert_not_called()
    finally:
        Session.close(session)
        engine.dispose()


@pytest.fixture
def output_path(tmp_path,monkeypatch):
    parent=tmp_path/"private"
    parent.mkdir(mode=0o700)
    original=os.fstat
    def owned(fd):
        values=list(original(fd));values[4]=1000
        return os.stat_result(values)
    monkeypatch.setattr(cli.os,"fstat",owned)
    return parent/"observations.json"


def test_output_exclusive_private_file_is_json_bounded_and_never_overwrites(output_path):
    leaf,fd=cli._output_parent(str(output_path))
    try:
        cli._write_output(fd,leaf,{"observations_only":True})
        assert output_path.stat().st_mode&0o777==0o600
        assert json.loads(output_path.read_text())=={"observations_only":True}
        with pytest.raises(Exception):
            cli._write_output(fd,leaf,{"overwritten":True})
        assert json.loads(output_path.read_text())=={"observations_only":True}
    finally:
        os.close(fd)


@pytest.mark.parametrize("failure",["parent_mode","owner","parent_symlink","symlink","existing","relative"])
def test_output_rejects_nonprivate_or_occupied_paths(output_path,monkeypatch,failure):
    selected=output_path
    if failure=="parent_mode":
        output_path.parent.chmod(0o755)
    elif failure=="owner":
        original=os.fstat
        def wrong(fd):
            values=list(original(fd));values[4]=0
            return os.stat_result(values)
        monkeypatch.setattr(cli.os,"fstat",wrong)
    elif failure=="parent_symlink":
        parent=output_path.parent.parent/"linked"
        parent.symlink_to(output_path.parent,target_is_directory=True)
        selected=parent/output_path.name
    elif failure=="symlink":
        output_path.symlink_to(output_path.parent/"missing")
    elif failure=="existing":
        output_path.write_text("existing")
    else:
        selected="relative.json"
    with pytest.raises(Exception):
        cli._output_parent(str(selected))


def test_output_size_guard_precedes_file_creation(output_path):
    leaf,fd=cli._output_parent(str(output_path))
    try:
        with pytest.raises(cli.InspectionError):
            cli._write_output(fd,leaf,{"large":"x"*cli.MAX_OUTPUT_BYTES})
        assert not output_path.exists()
    finally:
        os.close(fd)


@pytest.mark.parametrize("failure",[None,"principal","peer","inspect","PGHOSTADDR","PGSERVICE","PGSERVICEFILE","PGOPTIONS"])
def test_execute_checks_principal_environment_peer_and_closes_resources(output_path,monkeypatch,failure):
    for key in ("PGHOSTADDR","PGSERVICE","PGSERVICEFILE","PGOPTIONS"):
        monkeypatch.delenv(key,raising=False)
    principal=Mock(side_effect=RuntimeError("principal") if failure=="principal" else None)
    monkeypatch.setattr(cli,"verify_execution_principal",principal)
    if failure and failure.startswith("PG"):
        monkeypatch.setenv(failure,"untrusted")
    monkeypatch.setattr(cli,"selected_database_url",lambda _: "approved selected URL")
    engine=SimpleNamespace(dispose=Mock())
    build=Mock(return_value=engine)
    monkeypatch.setattr(cli,"create_engine",build)
    callbacks=[]
    def register(selected,name):
        assert selected is engine and name=="connect"
        def save(callback):
            callbacks.append(callback);return callback
        return save
    monkeypatch.setattr(cli.event,"listens_for",register)
    closed=Mock()
    class FakeSession:
        def __init__(self,selected):
            assert selected is engine
        def __enter__(self):
            peer="203.0.113.1" if failure=="peer" else "127.0.0.1"
            callbacks[0](SimpleNamespace(info=SimpleNamespace(hostaddr=peer)),None)
            return self
        def __exit__(self,*args):
            closed()
    monkeypatch.setattr(cli,"Session",FakeSession)
    inspect=Mock(return_value={"observations_only":True},
                 side_effect=RuntimeError("private") if failure=="inspect" else None)
    monkeypatch.setattr(cli,"inspect_records",inspect)
    args=SimpleNamespace(request_id=str(stored()["id"]),user_id=7,
                         database_env="/private/db.env",output=str(output_path))
    if failure:
        with pytest.raises(Exception):
            cli.execute(args)
        assert not output_path.exists()
    else:
        cli.execute(args)
        assert json.loads(output_path.read_text())=={"observations_only":True}
        assert principal.call_count==2
        build.assert_called_once_with("approved selected URL",hide_parameters=True,echo=False,
                                      connect_args={"connect_timeout":3})
    if failure in (None,"peer","inspect"):
        engine.dispose.assert_called_once_with()
    else:
        build.assert_not_called()
    if failure in (None,"inspect"):
        closed.assert_called_once_with()


def test_main_has_no_apply_or_auto_authorization_and_sanitizes_errors(monkeypatch,capsys):
    execute=Mock(side_effect=RuntimeError("secret password /private/path"))
    monkeypatch.setattr(cli,"execute",execute)
    assert cli.main([])==1
    execute.assert_not_called()
    argv=["--request-id",str(stored()["id"]),"--user-id","7",
          "--database-env","/private/db.env","--output","/private/out.json"]
    assert cli.main(argv+["--apply"])==1
    execute.assert_not_called()
    assert cli.main(argv)==1
    captured=capsys.readouterr()
    assert not captured.out
    assert "secret" not in captured.err and "/private/" not in captured.err
    execute.side_effect=None
    assert cli.main(argv)==0
    assert capsys.readouterr().out=="Inspection saved.\n"

def test_output_rechecks_private_parent_before_creating_file(output_path):
    leaf,fd=cli._output_parent(str(output_path))
    try:
        output_path.parent.chmod(0o755)
        with pytest.raises(cli.InspectionError):
            cli._write_output(fd,leaf,{"observations_only":True})
        assert not output_path.exists()
    finally:
        os.close(fd)


def test_failed_private_output_write_cleans_only_its_new_file(output_path,monkeypatch):
    leaf,fd=cli._output_parent(str(output_path))
    monkeypatch.setattr(cli.os,"fsync",Mock(side_effect=OSError("private I/O failure")))
    try:
        with pytest.raises(OSError):
            cli._write_output(fd,leaf,{"observations_only":True})
        assert not output_path.exists()
    finally:
        os.close(fd)


def test_cleanup_does_not_remove_concurrently_replaced_output(output_path,monkeypatch):
    leaf,fd=cli._output_parent(str(output_path))
    def replace_then_fail(descriptor):
        output_path.unlink()
        output_path.write_text("another file")
        raise OSError("private I/O failure")
    monkeypatch.setattr(cli.os,"fsync",replace_then_fail)
    try:
        with pytest.raises(OSError):
            cli._write_output(fd,leaf,{"observations_only":True})
        assert output_path.read_text()=="another file"
    finally:
        os.close(fd)


@pytest.mark.parametrize("invalid_url",[
    "postgresql+psycopg://u:p@remote.example.test:5432/development",
    "postgresql+psycopg://u:p@localhost:5432/development",
    "postgresql+psycopg://u:p@127.0.0.1/development",
    "postgresql+psycopg://u:p@127.0.0.1:5432/development?hostaddr=203.0.113.1",
    "sqlite:///unused",
])
def test_real_selected_database_url_rejects_unsafe_settings_before_engine(output_path,monkeypatch,invalid_url):
    selected=output_path.parent/"db.env"
    selected.write_text("DATABASE_URL="+invalid_url)
    monkeypatch.setattr(cli,"verify_execution_principal",lambda:None)
    engine=Mock(side_effect=AssertionError("must not construct an engine"))
    monkeypatch.setattr(cli,"create_engine",engine)
    args=SimpleNamespace(request_id=str(stored()["id"]),user_id=7,
                         database_env=str(selected),output=str(output_path))
    with pytest.raises(Exception):
        cli.execute(args)
    engine.assert_not_called()
    assert not output_path.exists()
