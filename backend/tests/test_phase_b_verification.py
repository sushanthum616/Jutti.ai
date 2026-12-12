"""Pure preview tests: simulated normalized facts, no provider or database."""
import ast
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import socket

import pytest

from app.contracts.pos import Feature, ObjectKind, object_key, parse_pos_record
from app.integrations.pos.boundary import (
    AdapterError, AdapterPage, PrivateCursor, ReadQuery, digest,
)
from app.integrations.pos.verification import PreviewVerificationSession

DATA=json.loads((Path(__file__).parent/'fixtures/phase_a_pos_records.json').read_text())


def query(operation='orders',**changes):
    data=dict(scope=deepcopy(DATA['sync_metadata']['scope']),operation=operation,
        window_start='2026-12-08T00:00:00Z',window_end='2026-12-09T00:00:00Z',
        page_size=20,source_generation=1,profile_id='simulator-v1',features=frozenset(Feature))
    data.update(changes);return ReadQuery.model_validate(data)


def fact(record_kind='external_order',*,version=1,obj=None,order_id='order-demo',**changes):
    data=deepcopy(DATA[record_kind]);data['revision'].update(source_version=f'v{version}',
        comparable_sequence=version,source_updated_at=f'2026-12-08T{11+version:02}:00:00Z')
    if obj is not None:data['identity']['external_object_id']=obj
    if record_kind=='external_order_line':
        data.update(order_id=order_id);data['identity']['parent_object_id']=order_id
    data.update(changes)
    return parse_pos_record(record_kind,data,features=frozenset(Feature))


def order_group(version=1,*,quantity='1',status='completed',line_id='line-demo',order_id='order-demo'):
    return (fact(version=version,obj=order_id,status=status),
            fact('external_order_line',version=version,obj=line_id,order_id=order_id,quantity=quantity))


def cursor(q,page,token):
    return PrivateCursor(query_key=q.key,page_number=page,value=token)


def page(q,records=None,*,number=1,next_token=None,event=None,**changes):
    records=order_group() if records is None else tuple(records)
    roots=tuple(r.identity.external_object_id for r in records if r.identity.object_kind==ObjectKind.ORDER)
    data=dict(query=q,page_number=number,records=records,complete_order_ids=roots,
        next_cursor=cursor(q,number+1,next_token) if next_token else None,
        delivery_event_id=event,evidence='SIMULATED',source_snapshot_key=digest('stable-simulator-snapshot'))
    data.update(changes);return AdapterPage.model_validate(data)


def assert_unchanged(session,before):
    assert session.checkpoint()==before


def test_first_page_and_exact_page_replay_create_one_current_preview():
    q=query();s=PreviewVerificationSession(q);p=page(q,event='event-1')
    result=s.accept(p)
    assert result.accepted==2 and result.current_objects==2 and result.complete
    before=s.checkpoint();replay=s.accept(p)
    assert replay.page_replay and replay.replays==2 and replay.accepted==0
    assert_unchanged(s,before)
    assert s.history_count==2


def test_repeated_facts_on_another_page_or_event_do_not_count_as_new_effects():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2',event='event-1'))
    p2=page(q,number=2,event='event-2')
    result=s.accept(p2,s.next_cursor)
    assert result.replays==2 and result.accepted==result.revised==0
    assert result.current_objects==2 and s.history_count==2


def test_revised_and_cancelled_order_keep_one_identity_and_update_preview():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2'))
    revised=s.accept(page(q,order_group(2,quantity='2'),number=2,next_token='cursor-3'),s.next_cursor)
    assert revised.revised==1 and revised.advanced==1 and revised.current_objects==2
    cancelled=s.accept(page(q,order_group(3,quantity='2',status='cancelled'),number=3),s.next_cursor)
    assert cancelled.revised==1 and cancelled.advanced==1
    current={r.identity.object_kind:r for r in s.current_records}
    assert current[ObjectKind.ORDER].status=='cancelled'
    assert str(current[ObjectKind.ORDER_LINE].quantity)=='2'
    assert s.history_count==6


def test_late_arriving_old_created_order_is_not_discarded_as_an_old_revision():
    q=query();s=PreviewVerificationSession(q)
    late=fact(created_at='2020-01-01T00:00:00Z')
    result=s.accept(page(q,(late,)))
    assert result.accepted==1


def test_stale_snapshot_cannot_restore_removed_line_or_change_newer_order():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2'))
    result=s.accept(page(q,order_group(2,line_id='new-line'),number=2,next_token='cursor-3'),s.next_cursor)
    assert result.removed_lines==1 and result.current_objects==2
    before_keys={r.identity.external_object_id for r in s.current_records}
    stale=s.accept(page(q,order_group(),number=3),s.next_cursor)
    assert stale.stale==2 and stale.accepted==stale.removed_lines==0
    assert {r.identity.external_object_id for r in s.current_records}==before_keys
    assert 'line-demo' not in before_keys and 'new-line' in before_keys


def test_complete_revised_snapshot_can_remove_all_lines_without_losing_history():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2'))
    result=s.accept(page(q,(fact(version=2,status='cancelled'),),number=2),s.next_cursor)
    assert result.removed_lines==1 and result.current_objects==1
    assert s.history_count==3
    restored=PreviewVerificationSession.from_checkpoint(q,s.checkpoint())
    assert len(restored.current_records)==1 and restored.history_count==3


def test_malformed_last_record_does_not_advance_any_local_state():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2'))
    before=s.checkpoint()
    malformed=page(q,order_group(2),number=2).model_copy(update={'records':(fact(version=2),{'customer_email':'SANITIZED'})})
    with pytest.raises(AdapterError):s.accept(malformed,s.next_cursor)
    assert_unchanged(s,before)


def test_conflicting_last_revision_rolls_back_staged_earlier_record_and_event():
    q=query();s=PreviewVerificationSession(q)
    # A catalog page lets the first record stage before a later record conflicts.
    q=query('catalog');s=PreviewVerificationSession(q)
    first=fact('catalog_item')
    second=fact('catalog_item',obj='item-2')
    s.accept(page(q,(first,second),next_token='cursor-2'))
    before=s.checkpoint()
    good=fact('catalog_item',version=2,name='Changed safely')
    bad=fact('catalog_item',obj='item-2',name='Conflicting same revision')
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        s.accept(page(q,(good,bad),number=2,event='conflicting-event'),s.next_cursor)
    assert_unchanged(s,before)


def test_same_event_with_changed_facts_is_conflict_and_does_not_advance_checkpoint():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2',event='event-1'))
    before=s.checkpoint()
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        s.accept(page(q,order_group(2),number=2,event='event-1'),s.next_cursor)
    assert_unchanged(s,before)


def test_same_parent_revision_cannot_smuggle_a_changed_line_set():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='cursor-2'));before=s.checkpoint()
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        s.accept(page(q,order_group(line_id='replacement'),number=2),s.next_cursor)
    assert_unchanged(s,before)


def test_new_parent_with_stale_child_or_child_from_future_snapshot_is_rejected():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,order_group(2),next_token='cursor-2'));before=s.checkpoint()
    for children in [(fact(version=3),fact('external_order_line',version=1)),
                     (fact(version=3),fact('external_order_line',version=4))]:
        with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
            s.accept(page(q,children,number=2),s.next_cursor)
        assert_unchanged(s,before)


def test_restart_after_interrupted_page_sequence_uses_original_private_continuation():
    q=query();s=PreviewVerificationSession(q)
    s.accept(page(q,next_token='PRIVATE-CONTINUATION'))
    checkpoint=s.checkpoint()
    assert 'PRIVATE-CONTINUATION' not in repr(checkpoint)
    assert 'PRIVATE-CONTINUATION' not in repr(s.next_cursor)
    assert 'PRIVATE-CONTINUATION' not in s.next_cursor.model_dump_json()
    restored=PreviewVerificationSession.from_checkpoint(q,checkpoint)
    result=restored.accept(page(q,order_group(2),number=2),restored.next_cursor)
    assert result.complete and result.current_objects==2
    assert not s.complete and s.next_cursor is not None


@pytest.mark.parametrize('change',[{'source_generation':2},{'profile_id':'other-profile'},
    {'window_start':'2026-12-08T01:00:00Z'},{'page_size':10},
    {'scope':dict(DATA['sync_metadata']['scope'],restaurant_id=2)}])
def test_checkpoint_cannot_cross_query_generation_profile_window_or_tenant(change):
    s=PreviewVerificationSession(query());s.accept(page(query(),next_token='cursor-2'))
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):
        PreviewVerificationSession.from_checkpoint(query(**change),s.checkpoint())


def test_changed_checkpoint_fails_internal_consistency_validation():
    q=query();s=PreviewVerificationSession(q);s.accept(page(q,next_token='cursor-2'))
    checkpoint=replace(s.checkpoint(),next_page=99)
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):
        PreviewVerificationSession.from_checkpoint(q,checkpoint)


def test_cursor_loops_and_wrong_tokens_are_rejected_without_progress():
    q=query();s=PreviewVerificationSession(q);s.accept(page(q,next_token='reused-token'))
    before=s.checkpoint()
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):
        s.accept(page(q,order_group(2),number=2,next_token='reused-token'),s.next_cursor)
    assert_unchanged(s,before)
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):
        s.accept(page(q,order_group(2),number=2),cursor(q,2,'wrong-token'))
    assert_unchanged(s,before)


def test_duplicate_page_with_altered_facts_is_not_a_replay():
    q=query();s=PreviewVerificationSession(q);s.accept(page(q,next_token='cursor-2'))
    before=s.checkpoint()
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        s.accept(page(q,order_group(2),next_token='cursor-2'))
    assert_unchanged(s,before)


@pytest.mark.parametrize('kind,status,amount', [('refund','completed',200),('refund','completed',1200),('void','completed',None)])
def test_partial_full_refund_and_void_are_preview_facts_without_stock_effects(kind,status,amount):
    q=query('corrections');s=PreviewVerificationSession(q)
    identity=dict(DATA['refund_void_fact']['identity'],fact_subtype=kind)
    money=None if amount is None else {'currency':'USD','minor_units':amount}
    correction=fact('refund_void_fact',identity=identity,kind=kind,status=status,amount=money)
    result=s.accept(page(q,(correction,)))
    assert result.accepted==1 and result.current_objects==1
    assert s.accept(page(q,(correction,))).replays==1


def test_errors_reveal_only_safe_code_and_no_retained_context():
    s=PreviewVerificationSession(query())
    with pytest.raises(AdapterError) as caught:
        s.accept({'authorization':'SANITIZED-SECRET-EXAMPLE'})
    assert str(caught.value)=='INVALID_RESPONSE'
    assert caught.value.__context__ is None
    assert 'SANITIZED' not in repr(caught.value)


def test_verifier_has_no_persistence_or_business_service_imports_and_needs_no_socket(monkeypatch):
    import app.integrations.pos.verification as module
    tree=ast.parse(Path(module.__file__).read_text())
    imports=[n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)]
    assert not any(x and x.startswith(('app.models','app.services','app.repositories','sqlalchemy','httpx')) for x in imports)
    def forbidden(*args,**kwargs):raise AssertionError('No network in preview verification')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    s=PreviewVerificationSession(query());receipt=s.accept(page(query()))
    assert receipt.accepted==2 and not hasattr(receipt,'revenue') and not hasattr(receipt,'stock_quantity')



def test_snapshot_change_between_pages_is_rejected_without_progress():
    q=query();s=PreviewVerificationSession(q);s.accept(page(q,next_token='cursor-2'))
    before=s.checkpoint()
    changed=page(q,order_group(2),number=2,source_snapshot_key=digest('changed-simulator-snapshot'))
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        s.accept(changed,s.next_cursor)
    assert_unchanged(s,before)


def test_checkpoint_restore_preserves_snapshot_fence():
    q=query();s=PreviewVerificationSession(q);s.accept(page(q,next_token='cursor-2'))
    restored=PreviewVerificationSession.from_checkpoint(q,s.checkpoint())
    before=restored.checkpoint()
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        restored.accept(page(q,order_group(2),number=2,source_snapshot_key=digest('different')),restored.next_cursor)
    assert_unchanged(restored,before)


def test_duplicate_page_with_new_event_records_only_delivery_evidence():
    q=query();s=PreviewVerificationSession(q);p=page(q,next_token='cursor-2',event='event-1')
    s.accept(p);before=s.checkpoint()
    replay=s.accept(page(q,next_token='cursor-2',event='event-2'))
    after=s.checkpoint()
    assert replay.page_replay and replay.replays==2
    assert after.pages==before.pages and after.next_page==before.next_page
    assert after.current_keys==before.current_keys and after.history==before.history
    assert len(after.deliveries)==len(before.deliveries)+1
    with pytest.raises(AdapterError,match='SOURCE_CONFLICT'):
        s.accept(page(q,order_group(2),number=2,event='event-2'),s.next_cursor)


def test_query_cannot_be_reassigned_through_public_property():
    s=PreviewVerificationSession(query())
    with pytest.raises(AttributeError):s.query=query(source_generation=2)



def test_simulator_pipeline_restart_and_retry_after_interruption():
    from datetime import datetime,timezone
    from app.integrations.pos.simulator import SimulatorPosAdapter
    fixture_path=Path(__file__).parent/'fixtures/phase_b_simulator.json'
    data=json.loads(fixture_path.read_text())
    adapter=SimulatorPosAdapter(data,visible_at=datetime(2026,12,9,tzinfo=timezone.utc))
    q=query(page_size=1)
    session=PreviewVerificationSession(q)
    first=adapter.read_page(q)
    session.accept(first)
    if session.next_cursor is not None:
        checkpoint=session.checkpoint()
        failed_data=deepcopy(data)
        failed_data['failures']=[{'operation':'orders','page_number':2,'code':'TIMEOUT'}]
        failed_adapter=SimulatorPosAdapter(failed_data,visible_at=datetime(2026,12,9,tzinfo=timezone.utc))
        with pytest.raises(AdapterError,match='TIMEOUT'):
            failed_adapter.read_page(q,session.next_cursor)
        assert_unchanged(session,checkpoint)
        session=PreviewVerificationSession.from_checkpoint(q,checkpoint)
        while not session.complete:
            supplied=session.next_cursor
            session.accept(adapter.read_page(q,supplied),supplied)
    assert session.complete
    assert len({object_key(r.identity) for r in session.current_records})==len(session.current_records)
