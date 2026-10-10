"""Real internal updates in a verified, owned migrated scratch database only."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event, Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, event, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, InventoryThreshold, User
from app.models import InventoryThresholdCommand, InventoryThresholdConfigurationEvent
from app.schemas.inventory_threshold_update import InventoryThresholdUpdateRequest
from app.services.inventory_threshold_configuration import InventoryThresholdConfigurationError
import app.services.inventory_threshold_update as service
from app.services.inventory_threshold_update import update_inventory_threshold, review_inventory_threshold
from app.services.inventory_low_stock import get_inventory_low_stock
from test_inventory_threshold_configuration_postgres import (
    db, invoke as initial, request as initial_request, rows, snapshot, wait_for_database_lock,
)


@pytest.fixture
def policy(db):
    return initial(db)


def value(db, policy, **changes):
    return InventoryThresholdUpdateRequest(ingredient_id=db["ingredient"],
        expected_threshold_id=policy.threshold_id, expected_revision=1,
        threshold_quantity=Decimal("20"), unit="grams", idempotency_key=uuid4()).model_copy(update=changes)


def invoke(db, request, actor=None, session=None):
    args=(db["restaurant"], db["actor"] if actor is None else actor, request)
    if session is not None:
        return update_inventory_threshold(session,*args)
    with Session(db["engine"]) as s:
        return update_inventory_threshold(s,*args)


def review(db, actor=None, ingredient=None, restaurant=None):
    with Session(db["engine"]) as s:
        result=review_inventory_threshold(s, db["restaurant"] if restaurant is None else restaurant,
            db["actor"] if actor is None else actor, db["ingredient"] if ingredient is None else ingredient)
        assert not s.in_transaction()
        return result


def reject(code, action):
    with pytest.raises(InventoryThresholdConfigurationError) as failure:
        action()
    assert failure.value.code==code
    assert str(failure.value)==code and failure.value.__cause__ is None


def unchanged_domains(before, after):
    for name in before.keys()-{"inventory_thresholds","inventory_threshold_commands","inventory_threshold_configuration_events"}:
        assert after[name]==before[name], name


def test_review_returns_scoped_exact_current_token_without_writes(db,policy):
    before=snapshot(db)
    token=review(db)
    assert token.restaurant_id==db["restaurant"] and token.ingredient_id==db["ingredient"]
    assert token.threshold_id==policy.threshold_id and token.revision==1
    assert token.threshold_quantity==Decimal("10") and token.unit=="grams"
    assert token.model_dump(mode="json")["threshold_quantity"]=="10.0000"
    assert snapshot(db)==before
    invoke(db,value(db,policy))
    assert review(db).revision==2 and review(db).threshold_quantity==Decimal("20")


def test_changed_update_has_exact_atomic_audit_and_preserves_all_other_records(db,policy):
    before=snapshot(db)
    request=value(db,policy)
    result=invoke(db,request)
    assert result.outcome=="updated" and result.threshold_id==policy.threshold_id
    assert result.previous_quantity==Decimal("10") and result.threshold_quantity==Decimal("20")
    assert result.previous_revision==result.expected_revision==1 and result.new_revision==2
    assert result.idempotency_key==request.idempotency_key and result.recorded_by_user_id==db["actor"]
    command=rows(db,InventoryThresholdCommand)[-1];audit=rows(db,InventoryThresholdConfigurationEvent)[-1]
    stored=rows(db,InventoryThreshold)[0]
    assert command["kind"]=="threshold_update" and command["expected_threshold_id"]==policy.threshold_id
    assert command["expected_revision"]==1 and audit["evidence_version"]==2
    assert audit["previous_quantity"]==Decimal("10") and audit["new_quantity"]==stored["threshold_quantity"]==Decimal("20")
    assert audit["previous_unit"]==audit["new_unit"]==stored["unit"]=="grams"
    assert audit["previous_revision"]==1 and audit["new_revision"]==stored["revision"]==2
    assert command["id"]==result.command_id==audit["command_id"] and audit["id"]==result.event_id
    assert command["registered_at"]==result.registered_at and audit["configured_at"]==result.configured_at
    unchanged_domains(before,snapshot(db))


def test_noop_records_one_event_without_policy_update_or_revision_increment(db,policy):
    request=value(db,policy,threshold_quantity=Decimal("10"))
    stored=rows(db,InventoryThreshold);statements=[]
    def capture(c,cu,sql,params,ctx,many):statements.append(sql.lower().lstrip())
    event.listen(db["engine"],"before_cursor_execute",capture)
    try:result=invoke(db,request)
    finally:event.remove(db["engine"],"before_cursor_execute",capture)
    assert result.outcome=="unchanged" and result.previous_revision==result.new_revision==1
    assert rows(db,InventoryThreshold)==stored
    assert not any(s.startswith("update inventory_thresholds") for s in statements)
    assert len(rows(db,InventoryThresholdConfigurationEvent))==2


@pytest.mark.parametrize("quantity",[Decimal("0"),Decimal("99.9999"),Decimal("99999999.9999")])
def test_exact_quantity_boundaries(db,policy,quantity):
    result=invoke(db,value(db,policy,threshold_quantity=quantity))
    assert result.threshold_quantity==quantity and rows(db,InventoryThreshold)[0]["threshold_quantity"]==quantity


@pytest.mark.parametrize("later",["update","inactive","unit_drift"])
def test_lost_response_replay_after_later_state_returns_original_without_write(db,policy,later):
    request=value(db,policy);original=invoke(db,request)
    if later=="update":invoke(db,value(db,policy,expected_revision=2,threshold_quantity=Decimal("30")))
    else:
        with db["engine"].begin() as c:
            c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(**({"is_active":False} if later=="inactive" else {"unit":"kg"})))
    before=snapshot(db);statements=[]
    def capture(c,cu,sql,params,ctx,many):statements.append(sql.lower().lstrip())
    event.listen(db["engine"],"before_cursor_execute",capture)
    try:
        for _ in range(12):assert invoke(db,request)==original
    finally:event.remove(db["engine"],"before_cursor_execute",capture)
    assert snapshot(db)==before
    assert not any(s.startswith(("insert","update","delete")) for s in statements)


@pytest.mark.parametrize("change",["quantity","unit","ingredient","actor","expected_id","expected_revision"])
def test_changed_input_successful_key_conflicts_without_any_mutation(db,policy,change):
    request=value(db,policy);invoke(db,request);before=snapshot(db)
    changes={"quantity":{"threshold_quantity":Decimal("21")},"unit":{"unit":"kg"},
        "ingredient":{"ingredient_id":db["ingredients"]["Chickpeas"]},
        "expected_id":{"expected_threshold_id":policy.threshold_id+1},"expected_revision":{"expected_revision":2}}
    reject("idempotency_conflict",lambda:invoke(db,request.model_copy(update=changes.get(change,{})),actor=db["manager"] if change=="actor" else None))
    assert snapshot(db)==before


@pytest.mark.parametrize("direction",["initial_to_update","update_to_initial"])
def test_shared_key_namespace_conflict_both_directions(db,policy,direction):
    if direction=="initial_to_update":
        before=snapshot(db)
        reject("idempotency_conflict",lambda:invoke(db,value(db,policy,idempotency_key=policy.idempotency_key)))
    else:
        request=value(db,policy);invoke(db,request);before=snapshot(db)
        reject("idempotency_conflict",lambda:initial(db,initial_request(db,idempotency_key=request.idempotency_key,threshold_quantity=Decimal("20"))))
    assert snapshot(db)==before


@pytest.mark.parametrize("case,code",[("missing_policy","threshold_not_found"),("missing_ingredient","ingredient_not_found"),
    ("foreign","ingredient_not_found"),("inactive","ingredient_inactive"),("unit","unit_mismatch"),
    ("policy_unit","threshold_state_inconsistent"),("stale","threshold_review_changed"),("wrong_id","threshold_review_changed")])
def test_rejected_execution_retains_intent_without_success_or_policy_write(db,policy,case,code):
    request=value(db,policy)
    if case=="missing_policy":request=request.model_copy(update={"ingredient_id":db["ingredients"]["Chickpeas"]})
    elif case=="missing_ingredient":request=request.model_copy(update={"ingredient_id":2147483647})
    elif case=="foreign":request=request.model_copy(update={"ingredient_id":db["foreign_ingredient"]})
    elif case=="unit":request=request.model_copy(update={"unit":"kg"})
    elif case=="stale":request=request.model_copy(update={"expected_revision":2})
    elif case=="wrong_id":request=request.model_copy(update={"expected_threshold_id":policy.threshold_id+1})
    elif case=="inactive":
        with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=False))
    else:
        with db["engine"].begin() as c:c.execute(update(InventoryThreshold).values(unit="kg"))
    before=snapshot(db)
    reject(code,lambda:invoke(db,request))
    after=snapshot(db)
    assert len(rows(db,InventoryThresholdCommand))==2
    for name in before.keys()-{"inventory_threshold_commands"}:assert after[name]==before[name]
    reject("idempotency_conflict",lambda:invoke(db,request.model_copy(update={"threshold_quantity":Decimal("22")})))


@pytest.mark.parametrize("replay",[False,True])
@pytest.mark.parametrize("case",["inactive","staff","foreign","missing"])
def test_actor_current_eligibility_on_new_and_replay(db,policy,replay,case):
    request=value(db,policy)
    if replay:invoke(db,request)
    actor=db["actor"]
    with db["engine"].begin() as c:
        if case=="inactive":c.execute(update(User).where(User.id==actor).values(is_active=False))
        elif case=="staff":c.execute(update(User).where(User.id==actor).values(role="staff"))
        elif case=="foreign":actor=db["foreign_actor"]
        else:actor=2147483647
    before=snapshot(db)
    reject("actor_not_eligible",lambda:invoke(db,request,actor=actor))
    assert snapshot(db)==before


def test_actor_revoked_between_phases_retains_only_registered_intent(db,policy,monkeypatch):
    original=service._authorize;calls=0
    def revoke(session,restaurant,actor):
        nonlocal calls
        calls+=1
        if calls==2:
            with db["engine"].begin() as c:c.execute(update(User).where(User.id==actor).values(is_active=False))
        return original(session,restaurant,actor)
    monkeypatch.setattr(service,"_authorize",revoke)
    reject("actor_not_eligible",lambda:invoke(db,value(db,policy)))
    assert len(rows(db,InventoryThresholdCommand))==2 and len(rows(db,InventoryThresholdConfigurationEvent))==1
    assert rows(db,InventoryThreshold)[0]["revision"]==1


def test_inactive_retention_reactivation_and_lowstock_boundary(db,policy):
    request=value(db,policy,threshold_quantity=Decimal("5000"))
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=False))
    before=rows(db,InventoryThreshold)
    reject("ingredient_inactive",lambda:invoke(db,request))
    assert rows(db,InventoryThreshold)==before
    with Session(db["engine"]) as s:
        item=next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status=="inactive"
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=True))
    result=invoke(db,request)
    assert result.previous_quantity==Decimal("10") and result.new_revision==2
    with Session(db["engine"]) as s:
        item=next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status=="low_stock" and item.threshold_quantity==Decimal("5000")


def test_missing_inventory_does_not_initialize_or_block_update(db,policy):
    with db["engine"].begin() as c:c.execute(delete(Inventory).where(Inventory.ingredient_id==db["ingredient"]))
    before=snapshot(db);invoke(db,value(db,policy));unchanged_domains(before,snapshot(db))
    with Session(db["engine"]) as s:
        item=next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status=="unknown_stock" and item.threshold_quantity==Decimal("20")


def test_aba_and_new_key_same_value_stale_review_are_rejected(db,policy):
    invoke(db,value(db,policy))
    invoke(db,value(db,policy,expected_revision=2,threshold_quantity=Decimal("10")))
    reject("threshold_review_changed",lambda:invoke(db,value(db,policy,threshold_quantity=Decimal("10"))))
    assert review(db).revision==3
    assert len(rows(db,InventoryThresholdConfigurationEvent))==3


def test_stale_reserved_key_cannot_be_rebound_but_fresh_review_new_key_succeeds(db,policy):
    request=value(db,policy);invoke(db,value(db,policy,threshold_quantity=Decimal("30")))
    reject("threshold_review_changed",lambda:invoke(db,request))
    reject("idempotency_conflict",lambda:invoke(db,request.model_copy(update={"expected_revision":2})))
    result=invoke(db,request.model_copy(update={"idempotency_key":uuid4(),"expected_revision":2}))
    assert result.new_revision==3 and len(rows(db,InventoryThresholdConfigurationEvent))==3


def test_revision_exhaustion_noop_and_replay(db,policy):
    with db["engine"].begin() as c:c.execute(update(InventoryThreshold).values(revision=2147483647))
    reject("threshold_revision_exhausted",lambda:invoke(db,value(db,policy,expected_revision=2147483647)))
    request=value(db,policy,expected_revision=2147483647,threshold_quantity=Decimal("10"))
    original=invoke(db,request)
    assert original.outcome=="unchanged" and original.new_revision==2147483647
    assert invoke(db,request)==original


@pytest.mark.parametrize("phase",[1,2])
@pytest.mark.parametrize("timing",["before_commit","after_commit"])
def test_uncertain_commit_recovered_with_same_key(db,policy,phase,timing):
    request=value(db,policy);calls=0
    with Session(db["engine"]) as s:
        def fail(session):
            nonlocal calls
            calls+=1
            if calls==phase:raise OperationalError("synthetic",{},Exception("synthetic transport failure"))
        event.listen(s,timing,fail)
        with pytest.raises(InventoryThresholdConfigurationError) as failure:invoke(db,request,session=s)
        assert failure.value.code=="commit_outcome_unknown"
        assert failure.value.phase==("registration" if phase==1 else "execution")
    evidence=rows(db,InventoryThresholdConfigurationEvent)
    result=invoke(db,request)
    assert result.new_revision==2
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==2
    if len(evidence)==2:assert result.event_id==evidence[-1]["id"] and result.configured_at==evidence[-1]["configured_at"]


def test_event_failure_rolls_back_quantity_revision_and_audit_but_keeps_intent(db,policy,monkeypatch):
    request=value(db,policy);original=service.insert_configuration_event
    def fail(*args,**kwargs):raise OperationalError("synthetic",{},Exception("synthetic storage failure"))
    monkeypatch.setattr(service,"insert_configuration_event",fail)
    reject("database_error",lambda:invoke(db,request))
    assert rows(db,InventoryThreshold)[0]["revision"]==1 and rows(db,InventoryThreshold)[0]["threshold_quantity"]==Decimal("10")
    assert len(rows(db,InventoryThresholdCommand))==2 and len(rows(db,InventoryThresholdConfigurationEvent))==1
    monkeypatch.setattr(service,"insert_configuration_event",original)
    assert invoke(db,request).new_revision==2


@pytest.mark.parametrize("changed",[False,True])
def test_same_key_concurrency_one_success_and_replay_or_conflict(db,policy,changed):
    first=value(db,policy);second=first.model_copy(update={"threshold_quantity":Decimal("21")}) if changed else first
    barrier=Barrier(2)
    def attempt(request):
        barrier.wait(timeout=10)
        try:return invoke(db,request)
        except InventoryThresholdConfigurationError as failure:return failure.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(attempt,request) for request in [first,second]]
        result=[f.result(timeout=30) for f in futures]
    if changed:assert sum(r=="idempotency_conflict" for r in result)==1
    else:assert result[0]==result[1]
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==2
    assert rows(db,InventoryThreshold)[0]["revision"]==2


@pytest.mark.parametrize("rollback",[False,True])
def test_different_key_waiter_observes_committed_revision_or_clean_rollback(db,policy,monkeypatch,rollback):
    first=value(db,policy);second=value(db,policy,threshold_quantity=Decimal("30"))
    held=Event();release=Event();original=service.insert_configuration_event
    def hold(*args,**kwargs):
        if kwargs["new_quantity"]==Decimal("20"):
            held.set();assert release.wait(15)
            if rollback:raise OperationalError("synthetic",{},Exception("synthetic rollback"))
        return original(*args,**kwargs)
    monkeypatch.setattr(service,"insert_configuration_event",hold)
    def attempt(request):
        try:return invoke(db,request)
        except InventoryThresholdConfigurationError as failure:return failure.code
    before=snapshot(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(attempt,first)
        try:
            assert held.wait(10);b=pool.submit(attempt,second)
            wait_for_database_lock(db,"ingredients");assert not b.done()
        finally:release.set()
        results=[a.result(timeout=20),b.result(timeout=20)]
    if rollback:
        assert results[0]=="database_error" and results[1].new_revision==2
        assert rows(db,InventoryThreshold)[0]["threshold_quantity"]==Decimal("30")
    else:
        assert results[0].new_revision==2 and results[1]=="threshold_review_changed"
        assert rows(db,InventoryThreshold)[0]["threshold_quantity"]==Decimal("20")
    assert len(rows(db,InventoryThresholdCommand))==3 and len(rows(db,InventoryThresholdConfigurationEvent))==2
    unchanged_domains(before,snapshot(db))


def test_distinct_noop_keys_can_both_audit_same_revision(db,policy):
    barrier=Barrier(2)
    def attempt():
        barrier.wait(timeout=10)
        return invoke(db,value(db,policy,threshold_quantity=Decimal("10")))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(attempt) for _ in range(2)];results=[f.result(timeout=30) for f in futures]
    assert all(r.outcome=="unchanged" and r.new_revision==1 for r in results)
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==3


@pytest.mark.parametrize("case,code",[("foreign_actor","actor_not_eligible"),("foreign_ingredient","ingredient_not_found"),
    ("missing_ingredient","ingredient_not_found"),("inactive","ingredient_inactive"),("missing_policy","threshold_not_found"),
    ("unit_drift","threshold_state_inconsistent")])
def test_review_scoping_eligibility_and_integrity_without_registration(db,policy,case,code):
    args={}
    if case=="foreign_actor":args["actor"]=db["foreign_actor"]
    elif case=="foreign_ingredient":args["ingredient"]=db["foreign_ingredient"]
    elif case=="missing_ingredient":args["ingredient"]=2147483647
    elif case=="missing_policy":args["ingredient"]=db["ingredients"]["Chickpeas"]
    else:
        with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(**({"is_active":False} if case=="inactive" else {"unit":"kg"})))
    before=snapshot(db)
    reject(code,lambda:review(db,**args))
    assert snapshot(db)==before


@pytest.mark.parametrize("case",["previous_quantity","previous_unit","revision","policy","actor","version","timestamp"])
def test_corrupt_replay_evidence_fails_closed_without_new_success(db,policy,monkeypatch,case):
    request=value(db,policy);invoke(db,request);original=service.get_configuration_event
    changes={"previous_quantity":{"previous_quantity":Decimal("20")},"previous_unit":{"previous_unit":"kg"},
        "revision":{"previous_revision":2},"policy":{"threshold_id":policy.threshold_id+1},
        "actor":{"recorded_by_user_id":db["manager"]},"version":{"evidence_version":1},"timestamp":{"configured_at":1}}
    def corrupt(*args):
        row=dict(original(*args));row.update(changes[case]);return row
    monkeypatch.setattr(service,"get_configuration_event",corrupt)
    before=snapshot(db)
    reject("threshold_command_inconsistent",lambda:invoke(db,request))
    assert snapshot(db)==before


@pytest.mark.parametrize("case",["previous_quantity","returned_quantity","returned_revision","missing_return"])
def test_fresh_evidence_and_cas_return_corruption_roll_back_real_mutation(db,policy,monkeypatch,case):
    if case=="previous_quantity":
        original=service.insert_configuration_event
        def corrupt(*args,**kwargs):
            row=dict(original(*args,**kwargs));row["previous_quantity"]=Decimal("12");return row
        monkeypatch.setattr(service,"insert_configuration_event",corrupt)
        code="threshold_command_inconsistent"
    else:
        original=service.update_threshold
        def corrupt(*args,**kwargs):
            result=original(*args,**kwargs)
            if case=="missing_return":return []
            row=dict(result[0]);row.update({"threshold_quantity":Decimal("21")} if case=="returned_quantity" else {"revision":3})
            return [row]
        monkeypatch.setattr(service,"update_threshold",corrupt)
        code="threshold_state_inconsistent"
    before=snapshot(db)
    reject(code,lambda:invoke(db,value(db,policy)))
    after=snapshot(db)
    for name in before.keys()-{"inventory_threshold_commands"}:assert after[name]==before[name]
    assert len(rows(db,InventoryThresholdCommand))==2


@pytest.mark.parametrize("kind",["activity","unit","actor"])
def test_supported_parent_mutation_waits_for_update_execution_locks(db,policy,monkeypatch,kind):
    held=Event();release=Event();original=service.insert_configuration_event
    def hold(*args,**kwargs):
        held.set();assert release.wait(15)
        return original(*args,**kwargs)
    monkeypatch.setattr(service,"insert_configuration_event",hold)
    def mutate():
        with db["engine"].begin() as c:
            if kind=="actor":c.execute(update(User).where(User.id==db["actor"]).values(is_active=False))
            else:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(**({"is_active":False} if kind=="activity" else {"unit":"kg"})))
    request=value(db,policy)
    with ThreadPoolExecutor(max_workers=2) as pool:
        execution=pool.submit(invoke,db,request)
        try:
            assert held.wait(10);change=pool.submit(mutate)
            wait_for_database_lock(db,"UPDATE users" if kind=="actor" else "UPDATE ingredients")
            assert not change.done()
        finally:release.set()
        result=execution.result(timeout=20);change.result(timeout=20)
    assert result.new_revision==2
    if kind=="actor":reject("actor_not_eligible",lambda:invoke(db,request))
    else:assert invoke(db,request)==result


@pytest.mark.parametrize("winner",["update","initial"])
def test_initial_and_update_writers_share_ingredient_lock_order(db,policy,monkeypatch,winner):
    import app.services.inventory_threshold_configuration as initial_service
    held=Event();release=Event()
    module=service if winner=="update" else initial_service
    original=module.insert_configuration_event
    def hold(*args,**kwargs):
        held.set();assert release.wait(15)
        return original(*args,**kwargs)
    monkeypatch.setattr(module,"insert_configuration_event",hold)
    request=value(db,policy)
    init_request=initial_request(db,idempotency_key=uuid4(),threshold_quantity=Decimal("10"))
    def initial_attempt():
        try:return initial(db,init_request)
        except InventoryThresholdConfigurationError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(invoke,db,request) if winner=="update" else pool.submit(initial_attempt)
        try:
            assert held.wait(10)
            second=pool.submit(initial_attempt) if winner=="update" else pool.submit(invoke,db,request)
            wait_for_database_lock(db,"ingredients");assert not second.done()
        finally:release.set()
        a=first.result(timeout=20);b=second.result(timeout=20)
    if winner=="update":assert a.new_revision==2 and b=="threshold_already_configured"
    else:assert a.outcome=="unchanged" and b.new_revision==2
    assert rows(db,InventoryThreshold)[0]["revision"]==2
    assert initial(db)==policy


@pytest.mark.parametrize("mode",["write","review"])
def test_blank_current_ingredient_unit_is_integrity_error_not_unit_mismatch(db,policy,mode):
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(unit=" "))
    before=snapshot(db)
    reject("threshold_state_inconsistent",lambda:invoke(db,value(db,policy)) if mode=="write" else review(db))
    after=snapshot(db)
    for name in before.keys()-{"inventory_threshold_commands"}:assert after[name]==before[name]
