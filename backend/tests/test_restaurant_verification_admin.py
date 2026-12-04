"""Offline development-review enrollment tests; never select or connect a database."""
import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import restaurant_verification_admin as cli
from app.identity_admin import load_enrollment as load_identity_enrollment
from app.services import restaurant_verification as service
from test_restaurant_verification_service import IDENTITY, review, stored


def policy(**changes):
    return dict(dict(version=1,kind=cli.KIND,linux_user="sushant10",uid=1000,
                     issuer=IDENTITY.issuer,subject=IDENTITY.subject,
                     submission_fingerprint=stored()["submission_fingerprint"],
                     database_host="127.0.0.1",database_port=5432,database_name="development",
                     request=review().model_dump(mode="json")),**changes)


@pytest.fixture
def enrollment(tmp_path,monkeypatch):
    folder=tmp_path/'private';folder.mkdir(mode=0o700)
    path=folder/'review.json';path.write_text(json.dumps(policy()));path.chmod(0o600)
    real_stat=os.fstat
    def enrolled_owner(fd):
        values=list(real_stat(fd));values[4]=1000
        return os.stat_result(values)
    monkeypatch.setattr(cli.os,"fstat",enrolled_owner)
    return path


def test_private_exact_policy_loads_and_audit_reference_requires_execution_principal(enrollment,monkeypatch):
    loaded=cli.load_review_enrollment(str(enrollment))
    check=Mock();monkeypatch.setattr(cli,"verify_execution_principal",check)
    authorize=cli.review_authorizer(loaded)
    assert authorize(review(),service._snapshot(stored()))==cli.REVIEWER
    check.assert_called_once_with()
    check.side_effect=RuntimeError("not enrolled")
    with pytest.raises(RuntimeError):authorize(review(),service._snapshot(stored()))


@pytest.mark.parametrize("changes", [dict(kind="restropilot-development-identity-create"),
    dict(kind="restropilot-development-identity-activate"),dict(uid=0),dict(uid=True),
    dict(linux_user="someone_else"),dict(version=2),dict(database_host="remote.example.test"),
    dict(database_port=0),dict(subject="bad subject"),dict(submission_fingerprint="x"*64)])
def test_other_policy_kinds_or_principals_are_rejected(changes):
    with pytest.raises(cli.ReviewEnrollmentError):cli._policy(policy(**changes))


def test_old_identity_runner_cannot_load_review_policy(enrollment):
    with pytest.raises(Exception):load_identity_enrollment(str(enrollment))


@pytest.mark.parametrize("kind",["public_file","public_parent","symlink","duplicate_key"])
def test_private_file_guards(enrollment,kind):
    selected=enrollment
    if kind=="public_file":enrollment.chmod(0o644)
    elif kind=="public_parent":enrollment.parent.chmod(0o755)
    elif kind=="symlink":
        selected=enrollment.parent/'link.json';selected.symlink_to(enrollment)
    else:enrollment.write_text('{"version":1,"version":1}')
    with pytest.raises(Exception):cli.load_review_enrollment(str(selected))


@pytest.mark.parametrize("which",["request","subject","fingerprint"])
def test_authorizer_pins_exact_command_identity_and_submission(enrollment,monkeypatch,which):
    monkeypatch.setattr(cli,"verify_execution_principal",lambda:None)
    authorize=cli.review_authorizer(cli.load_review_enrollment(str(enrollment)))
    command=review(reason="Changed") if which=="request" else review()
    snapshot=service._snapshot(stored())
    if which=="subject":snapshot=snapshot.model_copy(update={"subject":"OtherApplicant"})
    if which=="fingerprint":snapshot=snapshot.model_copy(update={"submission_fingerprint":"0"*64})
    with pytest.raises(cli.ReviewEnrollmentError):authorize(command,snapshot)


def test_runner_requires_explicit_apply_and_sanitizes_failures(monkeypatch,capsys):
    execute=Mock(side_effect=RuntimeError("private-token /private/filename"))
    monkeypatch.setattr(cli,"execute",execute)
    assert cli.main([])==1
    execute.assert_not_called()
    assert cli.main(['--enrollment','/private/policy','--database-env','/private/db','--apply'])==1
    text=capsys.readouterr().err
    assert 'private-token' not in text and '/private/' not in text
    assert 'no success confirmed' in text


@pytest.mark.parametrize("failure",[None,"host","port","database","PGHOSTADDR","PGSERVICE","PGSERVICEFILE","PGOPTIONS","peer","principal"])
def test_execute_checks_target_environment_and_peer_before_review(enrollment,monkeypatch,failure):
    from types import SimpleNamespace
    from sqlalchemy.engine import make_url
    for name in ("PGHOSTADDR","PGSERVICE","PGSERVICEFILE","PGOPTIONS"):
        monkeypatch.delenv(name,raising=False)
    principal=Mock()
    monkeypatch.setattr(cli,"verify_execution_principal",principal)
    if failure=="principal":principal.side_effect=RuntimeError("untrusted execution principal")
    host="remote.example.test" if failure=="host" else "127.0.0.1"
    port=5433 if failure=="port" else 5432
    database="other_database" if failure=="database" else "development"
    monkeypatch.setattr(cli,"selected_database_url",lambda _:make_url(
        f"postgresql+psycopg://unused:unused@{host}:{port}/{database}"))
    if failure and failure.startswith("PG"):monkeypatch.setenv(failure,"synthetic override")
    engine=SimpleNamespace(dispose=Mock())
    build=Mock(return_value=engine);monkeypatch.setattr(cli,"create_engine",build)
    listeners=[]
    def register(target,name):
        assert target is engine and name=="connect"
        def save(callback):listeners.append(callback);return callback
        return save
    monkeypatch.setattr(cli.event,"listens_for",register)
    class OwnedSession:
        def __init__(self,bound):assert bound is engine
        def __enter__(self):
            peer="203.0.113.1" if failure=="peer" else "127.0.0.1"
            listeners[0](SimpleNamespace(info=SimpleNamespace(hostaddr=peer)),None)
            return self
        def __exit__(self,*args):pass
    monkeypatch.setattr(cli,"Session",OwnedSession)
    review_call=Mock(return_value="private review receipt")
    monkeypatch.setattr(cli,"review_verification_request",review_call)
    args=SimpleNamespace(enrollment=str(enrollment),database_env="/private/db.env",apply=True)
    if failure:
        with pytest.raises(Exception):cli.execute(args)
        review_call.assert_not_called()
        if failure!="peer":build.assert_not_called()
    else:
        assert cli.execute(args)=="private review receipt"
        assert review_call.call_args.args[1]==review()
        assert callable(review_call.call_args.kwargs["authorize"])
    if failure in (None,"peer"):engine.dispose.assert_called_once_with()
