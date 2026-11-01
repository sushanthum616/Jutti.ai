"""Database-free activation transaction tests with independently supplied authority."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

import app.services.user_identity_provisioning as service
from app.schemas.user_identity import UserIdentityActivateRequest
from app.services.user_identity_activation_evidence import identity_activate_request_fingerprint
from test_user_identity_provisioning import setup, invoke as invoke_create, reject


@pytest.fixture
def activation(setup,monkeypatch):
    first=invoke_create(setup)
    session,create,authorize,rows,user=setup
    request=UserIdentityActivateRequest(command_ref=uuid4(),user_id=create.user_id,
        issuer=create.issuer,subject=create.subject,link_id=first.current.link_id,
        expected_version=1,approval_ref="synthetic-activation-approval",reason="Reviewed synthetic activation")
    def apply(s,link_id,expected):
        link=rows['links'][0]
        if link['id']!=link_id or link['lifecycle_version']!=expected or link['state']!='disabled':return None
        link.update(state='active',lifecycle_version=expected+1,updated_at=link['updated_at']+timedelta(seconds=1))
        return link
    monkeypatch.setattr(service,'activate_identity_link',apply)
    return setup,request,first


def invoke(data,request=None,authorize=None):
    setup,value,_=data
    return service.activate_user_identity_link(setup[0],request or value,authorize=authorize or setup[2])


def test_explicit_activation_advances_once_and_preserves_user_and_identity(activation):
    setup,request,first=activation;before=dict(setup[4]);result=invoke(activation)
    assert result.receipt.action=='activate' and result.receipt.outcome=='applied'
    assert result.receipt.previous_state=='disabled' and result.receipt.resulting_state=='active'
    assert result.current.lifecycle_version==2 and result.current.updated_at>first.current.updated_at
    assert result.current.created_at==first.current.created_at and setup[4]==before
    assert len(setup[3]['events'])==2 and len(setup[3]['links'])==1


def test_matching_retry_original_receipt_no_duplicate_event_or_timestamp(activation):
    first=invoke(activation)
    for _ in range(4):assert invoke(activation)==first
    assert len(activation[0][3]['events'])==2


@pytest.mark.parametrize('field,value',[('expected_version',2),('link_id',99),('reason','changed'),('approval_ref','changed'),('subject','other'),('issuer','https://other.example/pool')])
def test_reused_key_changed_input_conflicts(activation,field,value):
    invoke(activation)
    reject('identity_command_conflict',lambda:invoke(activation,activation[1].model_copy(update={field:value})))
    assert len(activation[0][3]['events'])==2


def test_changed_operator_and_lost_authority_cannot_replay(activation):
    invoke(activation)
    reject('identity_command_conflict',lambda:invoke(activation,authorize=lambda *a:'other-operator'))
    def deny(*a):raise PermissionError('private-secret')
    reject('identity_operator_not_authorized',lambda:invoke(activation,authorize=deny))


def test_service_requires_active_user_even_when_callback_accepts(activation):
    activation[0][4]['is_active']=False
    reject('identity_target_not_eligible',lambda:invoke(activation))
    assert activation[0][3]['links'][0]['state']=='disabled'


def test_inactive_user_cannot_replay_successful_activation(activation):
    invoke(activation);activation[0][4]['is_active']=False
    reject('identity_target_not_eligible',lambda:invoke(activation))
    assert len(activation[0][3]['events'])==2


def test_stale_new_command_conflicts_and_expected_current_active_no_change(activation):
    first=invoke(activation);request=activation[1].model_copy(update={'command_ref':uuid4()})
    reject('identity_version_conflict',lambda:invoke(activation,request))
    result=invoke(activation,request.model_copy(update={'expected_version':2}))
    assert result.receipt.outcome=='no_change' and result.current==first.current
    assert result.receipt.previous_version==result.receipt.resulting_version==2


@pytest.mark.parametrize('change',['missing','wrong_id','other_identity'])
def test_missing_or_wrong_immutable_link_leaves_no_activation(activation,change):
    setup,request,_=activation
    if change=='missing':setup[3]['links'].clear()
    elif change=='wrong_id':request=request.model_copy(update={'link_id':99})
    else:setup[3]['links'][0]['subject']='other-identity'
    code='identity_link_not_found' if change=='missing' else 'identity_link_conflict'
    reject(code,lambda:invoke(activation,request))
    assert len(setup[3]['events'])==1


def test_create_uuid_cannot_be_reused_for_activation(activation):
    request=activation[1].model_copy(update={'command_ref':activation[0][1].command_ref})
    reject('identity_command_conflict',lambda:invoke(activation,request))
    assert activation[0][3]['links'][0]['state']=='disabled'


def test_old_activation_retry_after_new_disable_does_not_reactivate(activation):
    first=invoke(activation);rows=activation[0][3];link=rows['links'][0]
    disable={**rows['events'][-1],'id':3,'command_ref':uuid4(),'action':'disable',
        'expected_version':2,'previous_version':2,'previous_state':'active',
        'resulting_version':3,'resulting_state':'disabled','request_fingerprint':'a'*64}
    rows['events'].append(disable);link.update(state='disabled',lifecycle_version=3)
    result=invoke(activation)
    assert result.receipt==first.receipt and result.current.state=='disabled'
    assert result.current.lifecycle_version==3 and len(rows['events'])==3


def test_canonical_activation_corruption_is_rejected_by_create_and_activation(activation):
    invoke(activation);activation[0][3]['events'][-1]['request_fingerprint']='a'*64
    reject('identity_evidence_inconsistent',lambda:invoke(activation))
    reject('identity_evidence_inconsistent',lambda:invoke_create(activation[0]))


def test_audit_failure_rolls_back_and_commit_failure_reports_uncertainty(activation,monkeypatch):
    def fail(*a,**kw):raise RuntimeError('private-secret')
    with monkeypatch.context() as m:
        m.setattr(service,'insert_identity_event',fail)
        reject('identity_database_error',lambda:invoke(activation))
    activation[0][0].rollback.assert_called_once()
    activation[0][3]['links'][0].update(state='disabled',lifecycle_version=1)
    activation[0][0].commit.side_effect=RuntimeError('private-secret')
    reject('identity_commit_outcome_unknown',lambda:invoke(activation))


def test_caller_transaction_and_pending_work_are_not_rolled_back(activation):
    activation[0][0].in_transaction.return_value=True
    reject('fresh_session_required',lambda:invoke(activation))
    activation[0][0].rollback.assert_not_called()


def test_invalid_constructed_input_fails_before_transaction(activation):
    request=activation[1].model_copy(update={'role':'owner'})
    before=activation[0][0].connection.call_count
    reject('identity_input_invalid',lambda:invoke(activation,request))
    assert activation[0][0].connection.call_count==before
