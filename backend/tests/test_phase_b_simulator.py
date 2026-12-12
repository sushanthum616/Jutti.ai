"""Read-only fixture tests; no POS account, network, app server or database."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import socket

from pydantic import SecretStr
import pytest

from app.contracts.pos import Feature, ObjectKind, Provider, Support, assess_revision, ImportDecision
from app.integrations.pos.boundary import (
    AdapterError, AdapterErrorCode, PosReadAdapter, PrivateCursor, ReadQuery,
)
from app.integrations.pos.simulator import PROFILE_ID, SimulatorPosAdapter

FIXTURE=Path(__file__).parent/'fixtures/phase_b_simulator.json'
DATA=json.loads(FIXTURE.read_text())
VISIBLE=datetime(2026,12,8,17,tzinfo=timezone.utc)


def data():return deepcopy(DATA)


def query(operation='orders',**changes):
    values=dict(scope=deepcopy(DATA['scope']),operation=operation,
        window_start='2026-12-08T00:00:00Z',window_end='2026-12-09T00:00:00Z',
        page_size=1,source_generation=1,profile_id=PROFILE_ID,features=frozenset())
    values.update(changes)
    return ReadQuery.model_validate(values)


def adapter(fixture=None,visible_at=VISIBLE):
    return SimulatorPosAdapter(data() if fixture is None else fixture,visible_at=visible_at)


def pages(reader,request):
    result=[];cursor=None
    while True:
        page=reader.read_page(request,cursor);result.append(page)
        if page.next_cursor is None:return result
        cursor=page.next_cursor
        assert len(result)<=1000


def test_labelled_simulator_implements_provider_neutral_protocol():
    reader=adapter();assert isinstance(reader,PosReadAdapter)
    cap=reader.get_capabilities()
    assert cap.provider==Provider.SIMULATOR and cap.environment.value=='simulated'
    assert cap.authentication_methods[0].value=='none'
    assert cap.capabilities.orders==Support.SUPPORTED
    assert cap.capabilities.inventory==Support.UNSUPPORTED
    assert cap.capabilities.webhooks==Support.UNSUPPORTED


def test_fixture_file_loader_returns_normalized_whole_order_page():
    reader=SimulatorPosAdapter.from_fixture(FIXTURE,visible_at=VISIBLE)
    first=reader.read_page(query())
    assert first.evidence=='SIMULATED' and first.complete_order_ids==('order-demo',)
    assert {r.identity.object_kind for r in first.records}=={ObjectKind.ORDER,ObjectKind.ORDER_LINE}
    assert first.records[1].quantity==Decimal('1')
    assert first.next_cursor is not None


def test_source_replays_revisions_cancellations_and_removed_lines_are_explicit():
    result=pages(adapter(),query())
    assert len(result)==5
    orders=[next(r for r in page.records if r.identity.object_kind==ObjectKind.ORDER) for page in result]
    assert assess_revision(orders[0],None)==ImportDecision.FIRST_IMPORT
    assert assess_revision(orders[1],orders[0])==ImportDecision.EXACT_REPLAY
    assert result[0].delivery_event_id==result[1].delivery_event_id
    assert assess_revision(orders[2],orders[1])==ImportDecision.ADVANCED_NO_EFFECT
    assert assess_revision(result[2].records[1],result[1].records[1])==ImportDecision.REVISED
    assert orders[3].status.value=='cancelled'
    assert {r.identity.external_object_id for r in result[2].records if r.identity.object_kind==ObjectKind.ORDER_LINE}=={'line-demo','line-extra'}
    assert {r.identity.external_object_id for r in result[3].records if r.identity.object_kind==ObjectKind.ORDER_LINE}=={'line-demo'}


def test_exact_page_repeat_is_identical_and_has_no_reader_state_effect():
    reader=adapter();first=reader.read_page(query())
    assert reader.replay_page(query(),1)==first
    assert reader.read_page(query())==first
    assert reader.read_page(query(),first.next_cursor).page_number==2


def test_pagination_never_splits_an_order_or_mixes_revisions():
    result=pages(adapter(),query(page_size=100))
    for page in result:
        identities=[(r.identity.object_kind,r.identity.external_object_id) for r in page.records]
        assert len(identities)==len(set(identities))
        assert len(page.complete_order_ids)==len(set(page.complete_order_ids))
    assert [page.page_number for page in result]==list(range(1,len(result)+1))


def test_delayed_record_uses_explicit_availability_not_created_time():
    early=adapter(visible_at=datetime(2026,12,8,15,tzinfo=timezone.utc))
    assert all('order-late' not in page.complete_order_ids for page in pages(early,query()))
    later=early.with_visibility(VISIBLE)
    late=[r for page in pages(later,query()) for r in page.records if r.identity.external_object_id=='order-late'][0]
    assert late.created_at.year==2020
    assert late.revision.source_updated_at.year==2026


def test_visibility_and_snapshot_change_invalidate_old_continuation():
    early=adapter(visible_at=datetime(2026,12,8,15,tzinfo=timezone.utc))
    cursor=early.read_page(query()).next_cursor
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):
        early.with_visibility(VISIBLE).read_page(query(),cursor)
    changed=data();changed['entries'][0]['records'][0]['name']='Changed Simulator Name'
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):adapter(changed).read_page(query(),cursor)


@pytest.mark.parametrize('change',[
    {'page_size':2},{'source_generation':2},{'profile_id':'other-profile'},
    {'window_start':'2026-12-08T10:00:00Z'}, {'operation':'catalog'},
])
def test_cursor_cannot_resume_another_query_contract(change):
    reader=adapter();cursor=reader.read_page(query()).next_cursor
    with pytest.raises(AdapterError):reader.read_page(query(**change),cursor)


def test_cursor_cannot_be_replaced_by_arbitrary_text():
    reader=adapter();original=reader.read_page(query()).next_cursor
    forged=PrivateCursor(query_key=original.query_key,page_number=original.page_number,value=SecretStr('PRIVATE-SENTINEL'))
    with pytest.raises(AdapterError,match='CURSOR_REJECTED') as caught:reader.read_page(query(),forged)
    assert 'PRIVATE-SENTINEL' not in str(caught.value) and caught.value.__context__ is None


def test_private_continuation_is_not_in_repr_or_json():
    page=adapter().read_page(query());secret=page.next_cursor.value.get_secret_value()
    assert secret not in repr(page) and secret not in page.model_dump_json()
    assert secret not in repr(page.next_cursor) and secret not in page.next_cursor.model_dump_json()


def test_minimal_catalog_and_locations_do_not_require_prices_or_modifiers():
    reader=adapter();catalog=pages(reader,query('catalog',page_size=100))
    assert sum(len(p.records) for p in catalog)==3
    assert all(r.identity.object_kind!=ObjectKind.MODIFIER for page in catalog for r in page.records)
    all_catalog=pages(reader,query('catalog',page_size=100,features=frozenset({Feature.MODIFIERS})))
    assert sum(len(p.records) for p in all_catalog)==4
    assert pages(reader,query('locations'))[0].records[0].name.startswith('Simulator')


def test_window_filter_is_half_open_and_no_missing_timestamp_is_fabricated():
    result=pages(adapter(),query(window_start='2026-12-08T13:00:00Z',window_end='2026-12-08T14:00:00Z'))
    assert len(result)==1 and result[0].records[0].revision.comparable_sequence==2
    changed=data();del changed['entries'][0]['records'][0]['revision']['source_updated_at']
    with pytest.raises(AdapterError):adapter(changed)


def test_partial_refund_remaining_refund_and_void_are_distinct_facts():
    result=pages(adapter(),query('corrections',features=frozenset({Feature.REFUNDS_VOIDS})))
    facts=[p.records[0] for p in result]
    assert len({r.identity.external_object_id for r in facts})==3
    assert sum(r.amount.minor_units for r in facts if r.kind=='refund')==1200
    assert [r.kind for r in facts]==['refund','refund','void']
    assert facts[-1].amount is None


@pytest.mark.parametrize('operation',['transactions','corrections'])
def test_optional_financial_capability_requires_feature(operation):
    with pytest.raises(AdapterError,match='UNSUPPORTED_CAPABILITY'):adapter().read_page(query(operation))


def test_transactions_are_read_only_status_facts():
    result=pages(adapter(),query('transactions',features=frozenset({Feature.TRANSACTION_STATUS})))
    assert result[0].records[0].amount.minor_units==1200


def test_declared_unsupported_capability_is_not_an_empty_success():
    changed=data();changed['unsupported_operations']=['orders']
    reader=adapter(changed)
    assert reader.get_capabilities().capabilities.orders==Support.UNSUPPORTED
    with pytest.raises(AdapterError,match='UNSUPPORTED_CAPABILITY'):reader.read_page(query())


@pytest.mark.parametrize('field',['customer','card_number','metadata','access_token','unknown_field'])
def test_unknown_or_prohibited_fixture_field_has_safe_rejection(field):
    changed=data();changed['entries'][-1]['records'][0][field]='PRIVATE-SENTINEL'
    with pytest.raises(AdapterError) as caught:adapter(changed)
    assert str(caught.value)=='PRIVACY_BOUNDARY_REJECTED'
    assert caught.value.__context__ is None and 'PRIVATE-SENTINEL' not in str(caught.value)


@pytest.mark.parametrize('change',[{'provider':'square','environment':'sandbox'}, {'restaurant_id':2}, {'external_location_id':'foreign'}])
def test_fixture_cannot_impersonate_real_or_foreign_scope(change):
    changed=data();changed['scope'].update(change)
    with pytest.raises(AdapterError):adapter(changed)


def test_query_cannot_select_another_location_or_restaurant():
    for key,value in [('restaurant_id',2),('external_location_id','foreign')]:
        changed=deepcopy(DATA['scope']);changed[key]=value
        with pytest.raises(AdapterError,match='LOCATION_NOT_FOUND'):adapter().read_page(query(scope=changed))


@pytest.mark.parametrize('code',['TIMEOUT','RATE_LIMITED','AUTH_FAILED','PARTIAL_RESPONSE','INVALID_RESPONSE'])
def test_failure_codes_do_not_keep_raw_provider_bodies(code):
    changed=data();changed['failures']=[dict(operation='orders',page_number=2,code=code)]
    reader=adapter(changed);first=reader.read_page(query())
    with pytest.raises(AdapterError) as caught:reader.read_page(query(),first.next_cursor)
    assert str(caught.value)==code and caught.value.__context__ is None
    assert vars(caught.value)=={'code':AdapterErrorCode(code)}


def test_interrupted_page_can_restart_with_same_cursor_after_transient_recovery():
    broken=data();broken['failures']=[dict(operation='orders',page_number=2,code='TIMEOUT')]
    first=adapter(broken).read_page(query());cursor=first.next_cursor
    with pytest.raises(AdapterError,match='TIMEOUT'):adapter(broken).read_page(query(),cursor)
    recovered=adapter().read_page(query(),cursor)
    assert recovered.page_number==2 and recovered==adapter().replay_page(query(),2)


def test_bad_last_record_prevents_any_page_return():
    changed=data();changed['entries'][-1]['records'][0]['amount']={'currency':'USD','minor_units':False}
    with pytest.raises(AdapterError):adapter(changed)


def test_source_revisions_cannot_mix_with_old_order_lines():
    changed=data();changed['entries'][7]['records'][1]['revision']['source_version']='v1'
    with pytest.raises(AdapterError):adapter(changed)


def test_fixture_no_network_and_no_domain_writes(monkeypatch):
    def forbidden(*args,**kwargs):raise AssertionError('Simulator attempted external effect')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    result=pages(adapter(),query())
    assert result[-1].next_cursor is None
    assert all(page.evidence=='SIMULATED' for page in result)


def test_loader_rejects_invalid_json_or_oversized_fixture(tmp_path):
    path=tmp_path/'not-fixture.json';path.write_text('{')
    with pytest.raises(AdapterError,match='INVALID_RESPONSE'):SimulatorPosAdapter.from_fixture(path,visible_at=VISIBLE)
    path.write_bytes(b' '*(2*1024*1024+1))
    with pytest.raises(AdapterError,match='INVALID_RESPONSE'):SimulatorPosAdapter.from_fixture(path,visible_at=VISIBLE)



def test_source_snapshot_key_binds_visibility_and_data_but_not_transient_failure():
    good=adapter().read_page(query())
    failed=data();failed['failures']=[dict(operation='orders',page_number=2,code='TIMEOUT')]
    assert adapter(failed).read_page(query()).source_snapshot_key==good.source_snapshot_key
    early=adapter(visible_at=datetime(2026,12,8,15,tzinfo=timezone.utc)).read_page(query())
    assert early.source_snapshot_key!=good.source_snapshot_key
    changed=data();changed['entries'][0]['records'][0]['name']='Different Simulator Kitchen'
    assert adapter(changed).read_page(query()).source_snapshot_key!=good.source_snapshot_key
