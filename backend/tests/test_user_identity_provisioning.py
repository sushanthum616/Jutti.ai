"""No network/DB: transaction admission, trusted-policy, error and replay boundaries."""
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.services.user_identity_provisioning as service
from app.schemas.user_identity import UserIdentityCreateRequest, UserIdentityActivateRequest
from app.services.user_identity_activation_evidence import identity_activate_request_fingerprint


@pytest.fixture
def setup(monkeypatch):
    session = MagicMock(spec=Session)
    session.in_transaction.return_value = False
    session.new = session.dirty = session.deleted = []
    bind = MagicMock(spec=Engine)
    bind.dialect = MagicMock()
    bind.dialect.name = "postgresql"
    session.get_bind.return_value = bind
    connection = session.connection.return_value
    connection.connection.driver_connection.autocommit = False
    connection.get_isolation_level.return_value = "READ COMMITTED"
    request = UserIdentityCreateRequest(command_ref=uuid4(), user_id=1,
        issuer="https://issuer.example/pool", subject="synthetic-subject",
        approval_ref="synthetic-approved", reason="Reviewed synthetic mapping")
    now = datetime.now(timezone.utc)
    rows = {"links": [], "events": []}
    user = {"id": 1, "restaurant_id": 2, "role": "manager", "is_active": True}
    authorize = MagicMock(return_value="synthetic-trusted-operator")
    monkeypatch.setattr(service, "lock_identity_command", MagicMock())
    monkeypatch.setattr(service, "lock_identity_user", MagicMock(return_value=user))
    monkeypatch.setattr(service, "lock_identity_claims", lambda *a: rows["links"])
    monkeypatch.setattr(service, "get_identity_command", lambda s,k: next((r for r in rows["events"] if r["command_ref"] == k), None))
    monkeypatch.setattr(service, "get_identity_history", lambda *a: rows["events"])
    def link(s, **v):
        row = {"id": 3, "created_at": now, "updated_at": now, **v}
        rows["links"].append(row)
        return row
    def event(s, **v):
        row = {"id": len(rows["events"]) + 1, "occurred_at": now, **v}
        rows["events"].append(row)
        return row
    monkeypatch.setattr(service, "insert_identity_link", link)
    monkeypatch.setattr(service, "insert_identity_event", event)
    return session, request, authorize, rows, user


def invoke(data, **changes):
    session, request, authorize, _, _ = data
    return service.create_user_identity_link(session, changes.get("request", request),
                                            authorize=changes.get("authorize", authorize))


def reject(code, action):
    with pytest.raises(service.UserIdentityProvisioningError) as caught:
        action()
    assert str(caught.value) == code and caught.value.code == code
    assert caught.value.__cause__ is None


def test_create_is_disabled_with_atomic_evidence_and_frozen_locked_facts(setup):
    session, request, authorize, rows, user = setup
    result = invoke(setup)
    assert result.receipt.outcome == "applied" and result.current.state == "disabled"
    assert result.current.lifecycle_version == 1 and len(rows["events"]) == 1
    assert user == {"id": 1, "restaurant_id": 2, "role": "manager", "is_active": True}
    authorize.assert_called_once_with(request, service.IdentityCreateTarget(1, 2, "manager", True))
    session.commit.assert_called_once()
    session.rollback.assert_not_called()


def test_matching_and_lost_response_retries_keep_receipt_and_reauthorize(setup):
    first = invoke(setup)
    for _ in range(3):
        assert invoke(setup) == first
    assert len(setup[3]["events"]) == len(setup[3]["links"]) == 1
    assert setup[2].call_count == 4


@pytest.mark.parametrize("field,value", [("reason", "changed"), ("approval_ref", "changed"), ("subject", "changed")])
def test_same_command_changed_input_conflicts(setup, field, value):
    invoke(setup)
    reject("identity_command_conflict", lambda: invoke(setup, request=setup[1].model_copy(update={field:value})))
    assert len(setup[3]["events"]) == 1


def test_changed_operator_conflicts_and_revoked_operator_sees_no_replay(setup):
    invoke(setup)
    reject("identity_command_conflict", lambda: invoke(setup, authorize=lambda *a:"other-operator"))
    def deny(*a): raise PermissionError("private provider error")
    reject("identity_operator_not_authorized", lambda: invoke(setup, authorize=deny))
    assert len(setup[3]["events"]) == 1


def test_new_key_same_triple_records_no_change(setup):
    first = invoke(setup)
    result = invoke(setup, request=setup[1].model_copy(update={"command_ref":uuid4()}))
    assert result.current == first.current
    assert result.receipt.outcome == "no_change" and len(setup[3]["events"]) == 2


@pytest.mark.parametrize("state", ["new", "dirty", "deleted", "transaction"])
def test_fresh_session_guard_does_not_touch_callers_work(setup, state):
    s = setup[0]
    if state == "transaction": s.in_transaction.return_value = True
    else: setattr(s, state, [object()])
    reject("fresh_session_required", lambda: invoke(setup))
    s.connection.assert_not_called();s.rollback.assert_not_called();s.commit.assert_not_called()


def test_connection_bind_and_non_postgres_rejected(setup):
    setup[0].get_bind.return_value = object()
    reject("engine_bound_session_required", lambda: invoke(setup))


@pytest.mark.parametrize("change", ["autocommit", "isolation"])
def test_transaction_contract_rolls_back(setup, change):
    c = setup[0].connection.return_value
    if change == "autocommit": c.connection.driver_connection.autocommit = True
    else: c.get_isolation_level.return_value = "REPEATABLE READ"
    reject("read_committed_transaction_required", lambda: invoke(setup))
    setup[0].rollback.assert_called_once(); setup[0].commit.assert_not_called()


def test_missing_policy_and_unvalidated_constructed_input_fail_before_sql(setup):
    reject("identity_operator_not_authorized", lambda: invoke(setup, authorize=None))
    invalid=setup[1].model_copy(update={"untrusted_role":"owner"})
    reject("identity_input_invalid", lambda: invoke(setup, request=invalid))
    setup[0].connection.assert_not_called()


def test_audit_failure_rolls_back_with_sanitized_error(setup, monkeypatch):
    def fail(*a, **k):raise RuntimeError("private-secret")
    monkeypatch.setattr(service,"insert_identity_event",fail)
    reject("identity_database_error",lambda:invoke(setup))
    setup[0].rollback.assert_called_once();setup[0].commit.assert_not_called()


def test_commit_failure_is_uncertain_not_claimed_rollback(setup):
    setup[0].commit.side_effect=RuntimeError("private-secret")
    reject("identity_commit_outcome_unknown",lambda:invoke(setup))
    assert len(setup[3]["events"])==1


def test_missing_target_and_corrupt_evidence_fail_safely(setup, monkeypatch):
    monkeypatch.setattr(service,"lock_identity_user",lambda *a:None)
    reject("identity_target_not_eligible",lambda:invoke(setup))


@pytest.mark.parametrize("corruption", ["fingerprint", "state", "no_history", "noncreate_command"])
def test_saved_evidence_current_state_and_global_action_collisions(setup, corruption):
    invoke(setup)
    rows=setup[3]
    if corruption=="fingerprint":rows["events"][0]["request_fingerprint"]="a"*64
    elif corruption=="state":rows["links"][0]["state"]="active"
    elif corruption=="no_history":rows["events"].clear()
    else:rows["events"][0]["action"]="activate"
    code={"fingerprint":"identity_evidence_inconsistent", "state":"identity_state_inconsistent",
          "no_history":"identity_evidence_inconsistent", "noncreate_command":"identity_command_conflict"}[corruption]
    reject(code,lambda:invoke(setup))


def lifecycle(data,action):
    rows=data[3];link=rows['links'][0];version=link['lifecycle_version'];state=link['state']
    active=data[4]['is_active']
    event={**rows['events'][0],'id':len(rows['events'])+1,'command_ref':uuid4(),
           'action':action,'outcome':'applied','expected_version':version,
           'previous_version':version,'previous_state':state,'resulting_version':version+1,
           'resulting_state':'active' if action=='activate' else 'disabled',
           'previous_user_is_active':active,'resulting_user_is_active':False if action=='offboard' else active,
           'request_fingerprint':'a'*64}
    if action=='activate':
        event['request_fingerprint']=identity_activate_request_fingerprint(event['operator_ref'], {k:event[k] for k in UserIdentityActivateRequest.model_fields})
    link.update(state=event['resulting_state'],lifecycle_version=version+1)
    data[4]['is_active']=event['resulting_user_is_active']
    rows['events'].append(event)
    return event


def test_old_create_replay_never_reapplies_after_activate_disable_offboard(setup):
    first=invoke(setup)
    lifecycle(setup,'activate')
    assert invoke(setup).current.state=='active'
    lifecycle(setup,'disable')
    assert invoke(setup).current.state=='disabled'
    lifecycle(setup,'offboard')
    result=invoke(setup)
    assert result.receipt==first.receipt and result.current.lifecycle_version==4
    assert not result.current.user_is_active and len(setup[3]['events'])==4


@pytest.mark.parametrize('action',['activate','disable','offboard'])
def test_no_change_lifecycle_history_is_read_without_reapplying(setup,action):
    first=invoke(setup)
    if action in {'activate','disable'}:lifecycle(setup,'activate')
    if action=='disable':lifecycle(setup,'disable')
    if action=='offboard':lifecycle(setup,'offboard')
    link=setup[3]['links'][0];active=setup[4]['is_active']
    event={**setup[3]['events'][0], 'id':len(setup[3]['events'])+1,'command_ref':uuid4(),
           'action':action,'outcome':'no_change','expected_version':link['lifecycle_version'],
           'previous_version':link['lifecycle_version'],'resulting_version':link['lifecycle_version'],
           'previous_state':link['state'],'resulting_state':link['state'],
           'previous_user_is_active':active,'resulting_user_is_active':active,'request_fingerprint':'a'*64}
    if action=='activate':
        event['request_fingerprint']=identity_activate_request_fingerprint(event['operator_ref'], {k:event[k] for k in UserIdentityActivateRequest.model_fields})
    setup[3]['events'].append(event)
    result=invoke(setup)
    assert result.receipt==first.receipt and result.current.state==link['state']


@pytest.mark.parametrize('field,value',[('previous_version',5),('expected_version',2),('previous_state','active'),('resulting_version',3),('resulting_state','disabled'),('previous_user_is_active',False),('request_fingerprint','invalid'),('reason',' ')])
def test_malformed_lifecycle_history_fails_closed(setup,field,value):
    invoke(setup);event=lifecycle(setup,'activate');event[field]=value
    reject('identity_evidence_inconsistent',lambda:invoke(setup))


def test_user_activity_can_change_independently_of_link_version(setup):
    first=invoke(setup);setup[4]['is_active']=False
    result=invoke(setup)
    assert result.receipt==first.receipt and result.receipt.resulting_user_is_active is True
    assert result.current.user_is_active is False and result.current.lifecycle_version==1
