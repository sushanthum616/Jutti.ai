"""Owned create transactions/concurrency on an empty, migrated scratch database."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
import os
from pathlib import Path
from threading import Barrier, Event
from uuid import uuid4
from time import monotonic, sleep

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, event, func, insert, inspect, select, text, update
from sqlalchemy.orm import Session

from app.models import Base, Ingredient, Inventory, Restaurant, User, UserIdentityEvent, UserIdentityLink
from app.schemas.user_identity import UserIdentityCreateRequest, UserIdentityActivateRequest
from app.services.user_identity_activation_evidence import identity_activate_request_fingerprint
import app.services.user_identity_provisioning as service
from test_user_identity_postgres import scratch_database_url, verify_scratch_connection


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    url = scratch_database_url(raw)
    head = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1]/"alembic.ini"))).get_current_head()
    engine = create_engine(url, hide_parameters=True, connect_args={"options":"-c lock_timeout=8000 -c statement_timeout=15000"})
    event.listen(engine,"connect",verify_scratch_connection)
    owned=False
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()"))==url.database
            assert c.scalar(text("SELECT version_num FROM alembic_version"))==head
            assert set(inspect(c).get_table_names())==set(Base.metadata.tables)|{"alembic_version"}
            assert all(c.scalar(select(func.count()).select_from(t))==0 for t in Base.metadata.sorted_tables)
        owned=True
        with engine.begin() as c:
            restaurant=c.scalar(insert(Restaurant).values(name="Synthetic identity scope",currency="USD",timezone="UTC").returning(Restaurant.id))
            foreign=c.scalar(insert(Restaurant).values(name="Synthetic foreign scope",currency="USD",timezone="UTC").returning(Restaurant.id))
            users=[c.scalar(insert(User).values(restaurant_id=restaurant if i<2 else foreign,name="Synthetic identity manager",email=f"synthetic-identity-{i}@example.invalid",role="manager",is_active=True).returning(User.id)) for i in range(3)]
            ingredient=c.scalar(insert(Ingredient).values(restaurant_id=restaurant,name="Synthetic ingredient",unit="grams",unit_cost=1).returning(Ingredient.id))
            c.execute(insert(Inventory).values(restaurant_id=restaurant,ingredient_id=ingredient,quantity_on_hand=7))
        yield dict(engine=engine,restaurant=restaurant,foreign=foreign,users=users)
    finally:
        if owned:
            with engine.begin() as c:
                assert c.scalar(text("SELECT current_database()"))==url.database
                for model in (UserIdentityEvent,UserIdentityLink,Inventory,Ingredient,User,Restaurant):
                    c.execute(delete(model))
            with engine.connect() as c:
                assert all(c.scalar(select(func.count()).select_from(t))==0 for t in Base.metadata.sorted_tables)
        engine.dispose()


def request(db,**changes):
    data=dict(command_ref=uuid4(),user_id=db["users"][0],issuer="https://issuer.example/pool",subject="synthetic-subject",approval_ref="reviewed-synthetic-association",reason="Synthetic transaction verification")
    data.update(changes)
    return UserIdentityCreateRequest(**data)


def authorizer(db, user_id=None, operator="synthetic-approved-operator"):
    selected=db["users"][0] if user_id is None else user_id
    def check(req,target):
        if (target.user_id!=selected or target.restaurant_id!=db["restaurant"]
                or target.role!="manager" or not target.is_active):
            raise PermissionError("Unapproved target")
        with pytest.raises(FrozenInstanceError):
            target.role="owner"
        return operator
    return check


def invoke(db,value,authorize=None):
    with Session(db["engine"]) as s:
        return service.create_user_identity_link(s,value,authorize=authorize or authorizer(db,value.user_id))


def snapshot(db):
    with db["engine"].connect() as c:
        return {t.name:list(c.execute(select(t).order_by(t.c.id)).tuples()) for t in Base.metadata.sorted_tables}


def reject(code,call):
    with pytest.raises(service.UserIdentityProvisioningError) as caught:call()
    assert str(caught.value)==code and caught.value.__cause__ is None


def test_create_and_replays_preserve_all_nonidentity_data(db):
    before=snapshot(db);value=request(db);first=invoke(db,value)
    assert first.current.state=="disabled" and first.current.lifecycle_version==1
    assert first.receipt.outcome=="applied"
    for _ in range(4):assert invoke(db,value)==first
    after=snapshot(db)
    for name in before.keys()-{"user_identity_links","user_identity_events"}:assert before[name]==after[name]
    assert len(after["user_identity_links"])==len(after["user_identity_events"])==1
    second=invoke(db,value.model_copy(update={"command_ref":uuid4()}))
    assert second.receipt.outcome=="no_change" and second.current==first.current
    assert len(snapshot(db)["user_identity_events"])==2


@pytest.mark.parametrize("field,value",[("reason","changed"),("approval_ref","changed"),("subject","foreign-subject"),("issuer","https://other.example/pool")])
def test_changed_input_same_key_conflicts_without_new_evidence(db,field,value):
    command=request(db);invoke(db,command);before=snapshot(db)
    reject("identity_command_conflict",lambda:invoke(db,command.model_copy(update={field:value})))
    assert snapshot(db)==before


def test_changed_operator_same_key_conflicts(db):
    value=request(db);invoke(db,value);before=snapshot(db)
    reject("identity_command_conflict",lambda:invoke(db,value,authorizer(db,operator="different-operator")))
    assert snapshot(db)==before


@pytest.mark.parametrize("change",["inactive","role","restaurant"])
def test_authority_and_locked_target_rechecked_on_replay(db,change):
    value=request(db);invoke(db,value)
    changes={"inactive":{"is_active":False},"role":{"role":"staff"},"restaurant":{"restaurant_id":db["foreign"]}}[change]
    with db["engine"].begin() as c:c.execute(update(User).where(User.id==value.user_id).values(**changes))
    before=snapshot(db)
    reject("identity_operator_not_authorized",lambda:invoke(db,value))
    assert snapshot(db)==before


@pytest.mark.parametrize("which",["user","identity"])
def test_immutable_claims_include_disabled_links(db,which):
    value=request(db);invoke(db,value);before=snapshot(db)
    changed=value.model_copy(update={"command_ref":uuid4(),**({"subject":"another-subject"} if which=="user" else {"user_id":db["users"][1]})})
    reject("identity_link_conflict",lambda:invoke(db,changed))
    assert snapshot(db)==before


def test_audit_insert_failure_rolls_back_link_and_all_other_rows(db,monkeypatch):
    before=snapshot(db)
    def fail(*a,**k):raise RuntimeError("synthetic-private-failure")
    monkeypatch.setattr(service,"insert_identity_event",fail)
    reject("identity_database_error",lambda:invoke(db,request(db)))
    assert snapshot(db)==before


def test_commit_success_lost_response_replays_original_event(db,monkeypatch):
    command=request(db);original=Session.commit
    def commit_then_lose(self):
        original(self)
        raise RuntimeError("synthetic transport loss after commit")
    with monkeypatch.context() as m:
        m.setattr(Session,"commit",commit_then_lose)
        reject("identity_commit_outcome_unknown",lambda:invoke(db,command))
    before=snapshot(db);result=invoke(db,command)
    assert result.receipt.outcome=="applied" and snapshot(db)==before


def test_new_transaction_required_without_rolling_back_caller_changes(db):
    with Session(db["engine"]) as s:
        s.begin()
        s.execute(update(User).where(User.id==db["users"][0]).values(name="Pending synthetic change"))
        reject("fresh_session_required",lambda:service.create_user_identity_link(s,request(db),authorize=authorizer(db)))
        assert s.in_transaction()
        s.rollback()
    assert not snapshot(db)["user_identity_links"]


def test_corrupt_current_link_is_rejected_without_repair(db):
    value=request(db);first=invoke(db,value)
    with db["engine"].begin() as c:c.execute(update(UserIdentityLink).where(UserIdentityLink.id==first.current.link_id).values(state="active",lifecycle_version=2))
    before=snapshot(db)
    reject("identity_state_inconsistent",lambda:invoke(db,value))
    assert snapshot(db)==before


def test_old_create_replay_reports_newer_state_without_activation(db):
    command=request(db);first=invoke(db,command)
    with db["engine"].begin() as c:
        c.execute(update(UserIdentityLink).where(UserIdentityLink.id==first.current.link_id).values(state="active",lifecycle_version=2,updated_at=func.clock_timestamp()))
        values=dict(link_id=first.current.link_id,user_id=command.user_id,issuer=command.issuer,subject=command.subject,command_ref=uuid4(),action="activate",outcome="applied",expected_version=1,previous_version=1,previous_state="disabled",resulting_version=2,resulting_state="active",previous_user_is_active=True,resulting_user_is_active=True,operator_ref="synthetic-lifecycle-fixture",approval_ref="synthetic-fixture-only",reason="Fixture represents later lifecycle evidence; no activation service",request_fingerprint="a"*64)
        values["request_fingerprint"]=identity_activate_request_fingerprint(values["operator_ref"], {k:values[k] for k in UserIdentityActivateRequest.model_fields})
        c.execute(insert(UserIdentityEvent).values(**values))
    before=snapshot(db);replay=invoke(db,command)
    assert replay.receipt==first.receipt and replay.current.state=="active" and replay.current.lifecycle_version==2
    assert snapshot(db)==before
    # A command UUID reserved by another action cannot become a create command.
    with db["engine"].connect() as c:key=c.scalar(select(UserIdentityEvent.command_ref).where(UserIdentityEvent.action=="activate"))
    reject("identity_command_conflict",lambda:invoke(db,command.model_copy(update={"command_ref":key})))


def race(db, commands):
    start=Barrier(2)
    def run(command):
        start.wait(timeout=5)
        try:return invoke(db,command)
        except service.UserIdentityProvisioningError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:return list(pool.map(run,commands))


@pytest.mark.parametrize("same_key",[True,False])
def test_concurrent_same_triple_is_one_creation_with_exact_replay_or_no_change(db,same_key):
    one=request(db);two=one if same_key else one.model_copy(update={"command_ref":uuid4()})
    results=race(db,[one,two])
    assert all(not isinstance(r,str) for r in results)
    assert sum(r.receipt.outcome=="applied" for r in results)==(2 if same_key else 1)
    saved=snapshot(db)
    assert len(saved["user_identity_links"])==1 and len(saved["user_identity_events"])==(1 if same_key else 2)


def test_concurrent_identity_claim_unique_race_rolls_back_then_conflicts(db,monkeypatch):
    barrier=Barrier(2);original=service.insert_identity_link
    def simultaneously(*a,**k):
        barrier.wait(timeout=5)
        return original(*a,**k)
    commands=[request(db),request(db,user_id=db["users"][1])]
    with monkeypatch.context() as m:
        m.setattr(service,"insert_identity_link",simultaneously)
        results=race(db,commands)
    assert sum(not isinstance(r,str) for r in results)==1
    assert "identity_transaction_retry_required" in results
    loser=commands[results.index("identity_transaction_retry_required")]
    before=snapshot(db)
    reject("identity_link_conflict",lambda:invoke(db,loser))
    assert snapshot(db)==before
    assert len(before["user_identity_links"])==len(before["user_identity_events"])==1


def test_concurrent_changed_payload_global_command_conflicts(db):
    one=request(db);two=one.model_copy(update={"reason":"different request"})
    results=race(db,[one,two])
    assert sum(not isinstance(r,str) for r in results)==1 and "identity_command_conflict" in results
    assert len(snapshot(db)["user_identity_events"])==1


def test_same_global_command_uuid_across_users_has_one_receipt(db):
    one=request(db);two=one.model_copy(update={"user_id":db["users"][1],"subject":"second-synthetic-subject"})
    results=race(db,[one,two])
    assert sum(not isinstance(r,str) for r in results)==1 and "identity_command_conflict" in results
    saved=snapshot(db)
    assert len(saved["user_identity_links"])==len(saved["user_identity_events"])==1


def test_same_user_different_identity_claims_cannot_both_win(db):
    one=request(db);two=one.model_copy(update={"command_ref":uuid4(),"subject":"different-synthetic-subject"})
    results=race(db,[one,two])
    assert sum(not isinstance(r,str) for r in results)==1 and "identity_link_conflict" in results
    saved=snapshot(db)
    assert len(saved["user_identity_links"])==len(saved["user_identity_events"])==1


def test_eligibility_is_rechecked_after_waiting_on_user_lock(db,monkeypatch):
    ready=Event();pid=[];original=service.lock_identity_user;command=request(db)
    def about_to_lock(session,user_id):
        pid.append(session.scalar(text("SELECT pg_backend_pid()")))
        ready.set()
        return original(session,user_id)
    monkeypatch.setattr(service,"lock_identity_user",about_to_lock)
    with db["engine"].connect() as holder,ThreadPoolExecutor(max_workers=1) as pool:
        transaction=holder.begin()
        holder.execute(update(User).where(User.id==command.user_id).values(role="staff"))
        future=pool.submit(invoke,db,command)
        try:
            assert ready.wait(timeout=5)
            until=monotonic()+5
            while monotonic()<until:
                blocked=holder.scalar(text("SELECT wait_event_type='Lock' FROM pg_stat_activity WHERE pid=:pid"),{"pid":pid[0]})
                if blocked:break
                sleep(0.02)
            assert blocked,"Writer never waited on locked User"
        finally:
            transaction.commit()
        with pytest.raises(service.UserIdentityProvisioningError,match="identity_operator_not_authorized"):
            future.result(timeout=8)
    assert not snapshot(db)["user_identity_links"] and not snapshot(db)["user_identity_events"]


def test_unrelated_constraint_failure_is_not_misclassified_as_retry(db,monkeypatch):
    before=snapshot(db);original=service.insert_identity_event
    def invalid(session,**values):
        return original(session,**{**values,"reason":None})
    monkeypatch.setattr(service,"insert_identity_event",invalid)
    reject("identity_database_error",lambda:invoke(db,request(db)))
    assert snapshot(db)==before
