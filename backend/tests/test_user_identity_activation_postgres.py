"""Explicit identity activation using real owned PostgreSQL transactions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from sqlalchemy import event, func, insert, select, text, update
from sqlalchemy.orm import Session

from app.models import User, UserIdentityEvent, UserIdentityLink
from app.schemas.user_identity import UserIdentityActivateRequest
import app.services.user_identity_provisioning as service
from test_user_identity_provisioning_postgres import (
    db, request as create_request, invoke as create_call, authorizer, snapshot, reject,
)


def prepare(db):
    create=create_request(db);first=create_call(db,create)
    request=UserIdentityActivateRequest(command_ref=uuid4(),user_id=create.user_id,
        issuer=create.issuer,subject=create.subject,link_id=first.current.link_id,
        expected_version=1,approval_ref='synthetic-activation-approval',reason='Reviewed synthetic activation')
    return create,first,request


def invoke(db,request,authorize=None):
    with Session(db['engine']) as session:
        return service.activate_user_identity_link(session,request,
            authorize=authorize or authorizer(db,request.user_id))


def test_applied_activation_has_durable_audit_database_timestamp_and_no_operational_change(db):
    create,first,command=prepare(db);before=snapshot(db)
    result=invoke(db,command);after=snapshot(db)
    assert result.current.state=='active' and result.current.lifecycle_version==2
    assert result.current.updated_at>first.current.updated_at
    assert result.current.created_at==first.current.created_at
    assert result.receipt.expected_version==result.receipt.previous_version==1
    assert result.receipt.resulting_version==2 and result.receipt.outcome=='applied'
    for name in before.keys()-{'user_identity_links','user_identity_events'}:assert before[name]==after[name]
    assert len(after['user_identity_links'])==1 and len(after['user_identity_events'])==2
    replay=create_call(db,create)
    assert replay.receipt==first.receipt and replay.current==result.current


def test_matching_retries_execute_no_dml_preserve_timestamp_and_original_result(db):
    _,_,command=prepare(db);first=invoke(db,command);before=snapshot(db);statements=[]
    def capture(conn,cursor,statement,params,context,many):statements.append(statement.lower().lstrip())
    event.listen(db['engine'],'before_cursor_execute',capture)
    try:
        for _ in range(5):assert invoke(db,command)==first
    finally:event.remove(db['engine'],'before_cursor_execute',capture)
    assert snapshot(db)==before
    assert not any(s.startswith(('insert','update','delete')) for s in statements)


@pytest.mark.parametrize('field,value',[('link_id',99999),('expected_version',2),('reason','changed'),('approval_ref','changed'),('subject','changed'),('issuer','https://other.example/pool'),('user_id','other_user')])
def test_same_key_changed_input_conflicts_without_second_transition(db,field,value):
    _,_,command=prepare(db);invoke(db,command);before=snapshot(db)
    if value=='other_user':value=db['users'][1]
    reject('identity_command_conflict',lambda:invoke(db,command.model_copy(update={field:value})))
    assert snapshot(db)==before


def test_same_key_changed_operator_conflicts(db):
    _,_,command=prepare(db);invoke(db,command);before=snapshot(db)
    reject('identity_command_conflict',lambda:invoke(db,command,authorizer(db,operator='other-operator')))
    assert snapshot(db)==before


def test_new_command_stale_version_conflicts_even_when_already_active(db):
    _,_,command=prepare(db);first=invoke(db,command)
    other=command.model_copy(update={'command_ref':uuid4()});before=snapshot(db)
    reject('identity_version_conflict',lambda:invoke(db,other))
    assert snapshot(db)==before
    accepted=other.model_copy(update={'expected_version':2})
    result=invoke(db,accepted)
    assert result.receipt.outcome=='no_change' and result.current==first.current
    assert result.receipt.resulting_version==2 and len(snapshot(db)['user_identity_events'])==3
    saved=snapshot(db)
    assert invoke(db,accepted)==result and snapshot(db)==saved
    reject('identity_command_conflict',lambda:invoke(db,accepted.model_copy(update={'reason':'changed'})))
    assert snapshot(db)==saved


@pytest.mark.parametrize('after_success',[False,True])
def test_inactive_user_is_denied_even_when_authorizer_accepts(db,after_success):
    _,_,command=prepare(db)
    if after_success:invoke(db,command)
    with db['engine'].begin() as c:c.execute(update(User).where(User.id==command.user_id).values(is_active=False))
    before=snapshot(db)
    reject('identity_target_not_eligible',lambda:invoke(db,command,lambda *a:'synthetic-trusted-operator'))
    assert snapshot(db)==before


@pytest.mark.parametrize('case',['missing','wrong_link','wrong_identity'])
def test_missing_or_incorrect_immutable_link_cannot_be_activated(db,case):
    if case=='missing':
        create=create_request(db)
        command=UserIdentityActivateRequest(**create.model_dump(),link_id=99999,expected_version=1)
    else:
        _,_,command=prepare(db)
        command=command.model_copy(update={'link_id':99999} if case=='wrong_link' else {'subject':'other-subject'})
    before=snapshot(db)
    reject('identity_link_not_found' if case=='missing' else 'identity_link_conflict',lambda:invoke(db,command))
    assert snapshot(db)==before


def test_real_link_update_and_timestamp_roll_back_if_audit_insert_fails(db,monkeypatch):
    _,_,command=prepare(db);before=snapshot(db);original=service.insert_identity_event
    def bad(session,**values):return original(session,**{**values,'reason':None})
    monkeypatch.setattr(service,'insert_identity_event',bad)
    reject('identity_database_error',lambda:invoke(db,command))
    assert snapshot(db)==before


def test_commit_succeeds_but_response_lost_replays_one_original_event(db,monkeypatch):
    _,_,command=prepare(db);original=Session.commit
    def lost(self):original(self);raise RuntimeError('synthetic lost response after commit')
    with monkeypatch.context() as patch:
        patch.setattr(Session,'commit',lost)
        reject('identity_commit_outcome_unknown',lambda:invoke(db,command))
    before=snapshot(db);result=invoke(db,command)
    assert result.current.lifecycle_version==2 and result.receipt.outcome=='applied'
    assert len(before['user_identity_events'])==2 and snapshot(db)==before


def test_old_activation_replay_after_later_disable_preserves_current_denial(db):
    _,_,command=prepare(db);first=invoke(db,command)
    with db['engine'].begin() as c:
        c.execute(update(UserIdentityLink).where(UserIdentityLink.id==command.link_id).values(state='disabled',lifecycle_version=3,updated_at=func.clock_timestamp()))
        c.execute(insert(UserIdentityEvent).values(link_id=command.link_id,user_id=command.user_id,issuer=command.issuer,subject=command.subject,command_ref=uuid4(),action='disable',outcome='applied',expected_version=2,previous_version=2,previous_state='active',resulting_version=3,resulting_state='disabled',previous_user_is_active=True,resulting_user_is_active=True,operator_ref='synthetic-later-policy',approval_ref='synthetic-fixture',reason='Later disable fixture, not a disable executor',request_fingerprint='a'*64))
    before=snapshot(db);replay=invoke(db,command)
    assert replay.receipt==first.receipt and replay.current.state=='disabled'
    assert replay.current.lifecycle_version==3 and snapshot(db)==before


def race(db,commands):
    barrier=Barrier(2)
    def call(command):
        barrier.wait(timeout=5)
        try:return invoke(db,command)
        except service.UserIdentityProvisioningError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:return list(pool.map(call,commands))


@pytest.mark.parametrize('same_key',[False,True])
def test_competing_activations_apply_once_with_stale_conflict_or_exact_replay(db,same_key):
    _,_,one=prepare(db);two=one if same_key else one.model_copy(update={'command_ref':uuid4()})
    results=race(db,[one,two]);saved=snapshot(db)
    assert len(saved['user_identity_events'])==2
    if same_key:
        assert results[0]==results[1] and results[0].current.lifecycle_version==2
    else:
        assert sum(not isinstance(r,str) for r in results)==1 and 'identity_version_conflict' in results


def test_global_command_create_activation_race_has_one_winner(db):
    create,_,activate=prepare(db);create=create.model_copy(update={'command_ref':activate.command_ref})
    start=Barrier(2)
    def call(action):
        start.wait(timeout=5)
        try:return create_call(db,create) if action=='create' else invoke(db,activate)
        except service.UserIdentityProvisioningError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(call,['create','activate']))
    assert sum(not isinstance(r,str) for r in results)==1 and 'identity_command_conflict' in results
    assert len(snapshot(db)['user_identity_events'])==2


def test_lock_wait_rechecks_authorization_before_activation(db,monkeypatch):
    _,_,command=prepare(db);ready=Event();pid=[];original=service.lock_identity_user
    def lock(session,user_id):
        pid.append(session.scalar(text('SELECT pg_backend_pid()')));ready.set()
        return original(session,user_id)
    monkeypatch.setattr(service,'lock_identity_user',lock)
    with db['engine'].connect() as holder,ThreadPoolExecutor(max_workers=1) as pool:
        txn=holder.begin();holder.execute(update(User).where(User.id==command.user_id).values(role='staff'))
        future=pool.submit(invoke,db,command)
        try:
            assert ready.wait(timeout=5)
            until=monotonic()+5
            while monotonic()<until:
                blocked=holder.scalar(text("SELECT wait_event_type='Lock' FROM pg_stat_activity WHERE pid=:pid"),{'pid':pid[0]})
                if blocked:break
                sleep(0.02)
            assert blocked
        finally:txn.commit()
        with pytest.raises(service.UserIdentityProvisioningError,match='identity_operator_not_authorized'):future.result(timeout=8)
    with db['engine'].connect() as c:
        assert c.scalar(select(UserIdentityLink.state))=='disabled'
        assert c.scalar(select(func.count()).select_from(UserIdentityEvent))==1


def test_tampered_canonical_activation_blocks_create_and_activation_replays(db):
    create,_,command=prepare(db);invoke(db,command)
    with db['engine'].begin() as c:c.execute(update(UserIdentityEvent).where(UserIdentityEvent.command_ref==command.command_ref).values(request_fingerprint='a'*64))
    before=snapshot(db)
    reject('identity_evidence_inconsistent',lambda:invoke(db,command))
    reject('identity_evidence_inconsistent',lambda:create_call(db,create))
    assert snapshot(db)==before
