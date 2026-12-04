"""Guarded PostgreSQL races/evidence and signed applicant isolation; no live identity calls."""
from concurrent.futures import ThreadPoolExecutor
import threading
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.main import create_app
from app.models.restaurant_verification import RestaurantVerificationRequestRecord as RequestRecord, RestaurantVerificationReview as Review
from app.services import restaurant_verification as service
from test_current_user_api_postgres import ISSUER, SyntheticRuntime, signed_access, signing_keys
from test_current_user_postgres import database_snapshot, db as resolver_db
from test_restaurant_verification_service import submission, review

IDENTITY = VerifiedCognitoIdentity(ISSUER,"SyntheticUnlinkedApplicant")
OTHER = VerifiedCognitoIdentity(ISSUER,"OtherSyntheticApplicant")
TABLES={"restaurant_verification_requests","restaurant_verification_reviews"}


@pytest.fixture
def verification_db(resolver_db):
    try:
        yield resolver_db
    finally:
        with resolver_db["engine"].begin() as connection:
            connection.execute(delete(Review))
            connection.execute(delete(RequestRecord))


def run(db, function, *args, **kwargs):
    with Session(db["engine"]) as session:
        return function(session,*args,**kwargs)


def allowed(command,snapshot):
    assert command.request_id==snapshot.id
    assert snapshot.subject in {IDENTITY.subject,OTHER.subject}
    return "synthetic-reviewed-operator"


def counts(db):
    with db["engine"].connect() as connection:
        return tuple(connection.scalar(select(func.count()).select_from(model)) for model in (RequestRecord,Review))


def operational_snapshot(db):
    rows,sequences=database_snapshot(db["engine"])
    return ({name:data for name,data in rows.items() if name not in TABLES},
            {key:value for key,value in sequences.items() if not key[1].startswith('restaurant_verification_')})


def create(db,identity=IDENTITY,command=None):
    return run(db,service.submit_verification_request,identity,command or submission())


def decide(db,receipt,**changes):
    command=review(request_id=receipt.request_id,**changes)
    return run(db,service.review_verification_request,command,authorize=allowed)


def test_submit_exact_replay_changed_input_and_one_immutable_application(verification_db):
    db=verification_db;before=operational_snapshot(db)
    first=create(db)
    assert first==create(db)
    for command,identity in [(submission(relationship="Different claim"),IDENTITY),
                             (submission(),OTHER),
                             (submission(command_ref=uuid4()),IDENTITY)]:
        with pytest.raises(service.RestaurantVerificationError,match="request_conflict"):
            create(db,identity,command)
    assert counts(db)==(1,0)
    assert run(db,service.get_own_verification_status,OTHER) is None
    assert operational_snapshot(db)==before


def test_review_retry_reauthorizes_and_original_receipt_survives_terminal_state(verification_db):
    db=verification_db;before=operational_snapshot(db)
    receipt=create(db)
    command=review(request_id=receipt.request_id)
    first=run(db,service.review_verification_request,command,authorize=allowed)
    assert run(db,service.review_verification_request,command,authorize=allowed)==first
    assert create(db)==receipt  # Original submission evidence is still original.
    def denied(*args):raise RuntimeError("reviewer no longer enrolled")
    with pytest.raises(service.RestaurantVerificationError,match="review_not_authorized"):
        run(db,service.review_verification_request,command,authorize=denied)
    with pytest.raises(service.RestaurantVerificationError,match="review_conflict"):
        decide(db,receipt,reason="Changed reason")
    current=run(db,service.get_own_verification_status,IDENTITY)
    assert current.state=="verified_pending_provisioning" and current.version==2
    assert counts(db)==(1,1) and operational_snapshot(db)==before


@pytest.mark.parametrize("same_command",[True,False])
def test_concurrent_submissions_create_one_request(verification_db,same_command):
    db=verification_db;barrier=threading.Barrier(2)
    def attempt(index):
        barrier.wait(timeout=10)
        try:return create(db,command=submission(command_ref=submission().command_ref if same_command else uuid4()))
        except service.RestaurantVerificationError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        result=list(pool.map(attempt,range(2)))
    assert counts(db)==(1,0)
    if same_command:assert result[0]==result[1]
    else:assert sum(value=="request_conflict" for value in result)==1


@pytest.mark.parametrize("same_command",[True,False])
def test_concurrent_review_decisions_serialize_without_duplicate_evidence(verification_db,same_command):
    db=verification_db;receipt=create(db);barrier=threading.Barrier(2)
    def attempt(index):
        command=review(request_id=receipt.request_id,
                       command_ref=review().command_ref if same_command else uuid4(),
                       decision="rejected" if index and not same_command else "verified_pending_provisioning")
        barrier.wait(timeout=10)
        try:return run(db,service.review_verification_request,command,authorize=allowed)
        except service.RestaurantVerificationError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(attempt,range(2)))
    assert counts(db)==(1,1)
    if same_command:assert result[0]==result[1]
    else:assert sum(value=="review_conflict" for value in result)==1


def test_failed_state_write_rolls_back_inserted_review_evidence(verification_db,monkeypatch):
    db=verification_db;receipt=create(db)
    def fail(*args):raise RuntimeError("private evidence-write failure")
    with monkeypatch.context() as patch:
        patch.setattr(service.repository,"finish_review",fail)
        with pytest.raises(RuntimeError):decide(db,receipt)
    assert counts(db)==(1,0)
    assert run(db,service.get_own_verification_status,IDENTITY).state=="pending_review"
    decide(db,receipt)
    assert counts(db)==(1,1)


def test_lost_commit_confirmation_recovers_review_with_original_command(verification_db):
    db=verification_db;receipt=create(db);command=review(request_id=receipt.request_id)
    class LostConfirmation(Session):
        def commit(self):
            super().commit()
            raise RuntimeError("simulated lost confirmation after actual commit")
    with LostConfirmation(db["engine"]) as session:
        with pytest.raises(service.RestaurantVerificationError,match="commit_outcome_unknown"):
            service.review_verification_request(session,command,authorize=allowed)
    recovered=run(db,service.review_verification_request,command,authorize=allowed)
    assert recovered.request_id==receipt.request_id and counts(db)==(1,1)


def test_status_snapshot_does_not_mix_uncommitted_decision_and_request(verification_db,monkeypatch):
    db=verification_db;receipt=create(db);ready=threading.Event();release=threading.Event()
    original=service.repository.finish_review
    def delayed(*args):
        result=original(*args);ready.set()
        if not release.wait(8):raise RuntimeError("test synchronization timeout")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(service.repository,"finish_review",delayed)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(decide,db,receipt)
            try:
                assert ready.wait(8)
                assert run(db,service.get_own_verification_status,IDENTITY).state=="pending_review"
            finally:release.set()
            future.result(timeout=10)
    assert run(db,service.get_own_verification_status,IDENTITY).state=="verified_pending_provisioning"


def test_signed_unknown_applicant_can_apply_but_verification_never_grants_operational_access(verification_db,signing_keys):
    db=verification_db;before=operational_snapshot(db)
    runtime=SyntheticRuntime(ISSUER,signing_keys[0],[])
    app=create_app(auth_runtime=runtime,auth_session_factory=lambda:Session(db["engine"]))
    own={"Authorization":"Bearer "+signed_access(signing_keys[0],IDENTITY)}
    other={"Authorization":"Bearer "+signed_access(signing_keys[0],OTHER)}
    path='/api/v1/onboarding/restaurant-verification'
    with TestClient(app) as client:
        assert client.get('/api/v1/auth/me',headers=own).status_code==403
        assert client.get(path,headers=own).status_code==404
        result=client.post(path,headers=own,json=submission().model_dump(mode='json'))
        assert result.status_code==201
        from app.schemas.restaurant_verification import VerificationSubmissionReceipt
        receipt=VerificationSubmissionReceipt.model_validate_json(result.content)
        assert client.get(path,headers=other).status_code==404
        decide(db,receipt)
        current=client.get(path,headers=own)
        assert current.status_code==200 and current.json()['state']=='verified_pending_provisioning'
        assert not any(key in current.json() for key in ['subject','issuer','reviewer_ref','authority_evidence_ref','contact_email','restaurant_id','role'])
        assert client.get('/api/v1/auth/me',headers=own).status_code==403
        assert client.get('/api/v1/restaurants/1/orders/saved',headers=own).status_code==403
    assert operational_snapshot(db)==before and db['engine'].pool.checkedout()==0


def test_migration_empty_roundtrip_and_history_guard_use_real_postgresql(verification_db):
    from pathlib import Path
    db=verification_db;config=Config(str(Path(__file__).parents[1]/'alembic.ini'))
    revision=ScriptDirectory.from_config(config).get_revision('c82d9f1a640e').module
    with db['engine'].begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            revision.downgrade()
            assert not TABLES.intersection(inspect(connection).get_table_names())
            revision.upgrade()
            assert TABLES.issubset(inspect(connection).get_table_names())
    receipt=create(db)
    with db['engine'].begin() as connection:
        with pytest.raises(DBAPIError) as caught:
            with connection.begin_nested():
                with Operations.context(MigrationContext.configure(connection)):
                    revision.downgrade()
        assert getattr(caught.value.orig,'sqlstate',None)=='55000'
        assert TABLES.issubset(inspect(connection).get_table_names())
    assert run(db,service.get_own_verification_status,IDENTITY).request_id==receipt.request_id
