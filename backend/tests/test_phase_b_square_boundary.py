"""No authenticated Square request or invented operational response schema."""
from copy import deepcopy
from datetime import datetime,timezone
import json
import socket
import pytest
from pydantic import ValidationError

from app.contracts.pos import Capability,SourceScope,Support
from app.integrations.pos.boundary import (
    AdapterError,AdapterErrorCode,AdapterPage,PrivateCursor,PosReadAdapter,
    ReadQuery,checked_page,checked_query,
)
from app.integrations.pos.square import (
    PROFILE_ID,MINIMUM_SCOPE_CANDIDATES,SquarePosAdapter,
    inspect_graphql_envelope,map_http_failure,
)


def scope(**changes):
    data=dict(restaurant_id=1,provider='square',environment='sandbox',external_merchant_id='merchant-fixture',external_location_id='location-fixture');data.update(changes)
    return SourceScope.model_validate(data)


def query(**changes):
    data=dict(scope=scope(),operation='orders',window_start='2026-12-08T00:00:00Z',window_end='2026-12-09T00:00:00Z',source_generation=1,profile_id=PROFILE_ID);data.update(changes)
    return ReadQuery.model_validate(data)


def test_square_is_protocol_compatible_but_never_claims_verified_support():
    adapter=SquarePosAdapter(scope())
    assert isinstance(adapter,PosReadAdapter)
    declaration=adapter.get_capabilities()
    for name,value in declaration.capabilities:
        assert value in {Support.UNVERIFIED,Support.UNSUPPORTED}
    status=adapter.verification_status()
    assert not status.live_admitted and not status.network_available
    assert len(status.missing_evidence)>=6
    assert 'PAYMENTS_READ' not in MINIMUM_SCOPE_CANDIDATES


@pytest.mark.parametrize('operation',['locations','catalog','orders'])
def test_square_stops_before_network_for_every_unverified_read(monkeypatch,operation):
    def prohibited(*a,**k):raise AssertionError('Unapproved provider request')
    monkeypatch.setattr(socket.socket,'connect',prohibited)
    with pytest.raises(AdapterError,match='SCHEMA_MISMATCH'):
        SquarePosAdapter(scope()).read_page(query(operation=operation))


@pytest.mark.parametrize('operation',['transactions','corrections'])
def test_payment_expansion_is_not_available(operation):
    with pytest.raises(AdapterError,match='UNSUPPORTED_CAPABILITY'):
        SquarePosAdapter(scope()).read_page(query(operation=operation))


@pytest.mark.parametrize('change',[{'restaurant_id':2},{'external_merchant_id':'other'},{'external_location_id':'other'}])
def test_foreign_bindings_are_not_silently_selected(change):
    with pytest.raises(AdapterError,match='LOCATION_NOT_FOUND'):
        SquarePosAdapter(scope()).read_page(query(scope=scope(**change)))


def test_production_and_simulator_scope_are_refused():
    with pytest.raises(AdapterError,match='LOCATION_NOT_FOUND'):
        SquarePosAdapter(scope(environment='production'))
    with pytest.raises(AdapterError):SquarePosAdapter({'provider':'simulator','environment':'simulated'})


def test_no_caller_review_manifest_or_token_can_unlock_the_reader():
    with pytest.raises(TypeError):SquarePosAdapter(scope(),approved=True)
    with pytest.raises(TypeError):SquarePosAdapter(scope(),access_token='SANITIZED-NOT-A-TOKEN')
    with pytest.raises(AdapterError):SquarePosAdapter(scope()).read_page(query(profile_id='forged-approved-profile'))


@pytest.mark.parametrize('payload',[
    {'data':{},'errors':[{'message':'SANITIZED-SECRET-SENTINEL','extensions':{'token':'SANITIZED-SECRET-SENTINEL'}}]},
    {'errors':[{'message':'SANITIZED-SECRET-SENTINEL'}]},
    {'data':{},'errors':'SANITIZED-SECRET-SENTINEL'},
])
def test_partial_graphql_errors_cannot_return_data_or_echo_error_bodies(payload):
    with pytest.raises(AdapterError,match='PARTIAL_RESPONSE') as caught:
        inspect_graphql_envelope(payload)
    assert 'SANITIZED' not in str(caught.value) and 'SANITIZED' not in repr(caught.value)
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    frame=caught.value.__traceback__
    while frame:
        if frame.tb_frame.f_code.co_name=='inspect_graphql_envelope':
            assert frame.tb_frame.f_locals['payload'] is None
        frame=frame.tb_next


@pytest.mark.parametrize('key',['extensions','customer','access_token','card_number','metadata'])
def test_unrelated_envelope_fields_are_rejected(key):
    with pytest.raises(AdapterError,match='PRIVACY_BOUNDARY_REJECTED'):
        inspect_graphql_envelope({'data':{},key:'SANITIZED-REJECTED'})


@pytest.mark.parametrize('payload',[None,[],{}, {'data':None}, {'data':[]},'{bad',b'\xff','{"data":{},"data":{}}','{"data":NaN}'])
def test_invalid_envelopes_fail_without_exception_context(payload):
    with pytest.raises(AdapterError) as caught:inspect_graphql_envelope(payload)
    assert caught.value.__context__ is None


def test_documented_envelope_shape_is_not_field_or_schema_admission():
    result=inspect_graphql_envelope({'data':{}})
    assert result.contains_data and not result.schema_verified and not result.live_admitted
    assert set(result.model_dump())=={'contains_data','schema_verified','live_admitted'}
    # No opaque data or unknown node is projected into a normalized POS record.
    other=inspect_graphql_envelope({'data':{'unverified_node':{'value':'SANITIZED-REJECTED'}}})
    assert 'SANITIZED' not in other.model_dump_json()


def test_bounded_payload_and_safe_status_classification():
    with pytest.raises(AdapterError,match='CAPACITY_EXCEEDED'):inspect_graphql_envelope('x'*(1024*1024+1))
    for status,expected in [(401,'AUTH_FAILED'),(403,'AUTH_FAILED'),(429,'RATE_LIMITED'),(408,'TIMEOUT'),(504,'TIMEOUT'),(500,'INVALID_RESPONSE')]:
        assert map_http_failure(status).value==expected
    assert map_http_failure(True)==AdapterErrorCode.INVALID_RESPONSE
    assert str(AdapterError('SANITIZED-SECRET-SENTINEL'))=='INVALID_RESPONSE'


def test_private_cursors_cannot_serialize_values_or_change_query_scope():
    q=query();cursor=PrivateCursor(query_key=q.key,page_number=2,value='SANITIZED-PRIVATE-CURSOR')
    assert 'SANITIZED' not in repr(cursor) and 'SANITIZED' not in cursor.model_dump_json()
    other=cursor.model_copy(update={'page_number':3})
    assert cursor.token_key==other.token_key  # repeat token still detectable at another position
    with pytest.raises(AdapterError,match='CURSOR_REJECTED'):
        SquarePosAdapter(scope()).read_page(query(source_generation=2),cursor)


@pytest.mark.parametrize('changes',[{'source_generation':0},{'page_size':101},{'window_end':'2026-12-08T00:00:00Z'},{'window_end':'2027-12-08T00:00:00Z'}])
def test_read_query_is_bounded(changes):
    data=query().model_dump();data.update(changes)
    with pytest.raises(AdapterError):checked_query(data)


def test_page_shape_requires_explicit_source_snapshot_identity():
    value=dict(query=query(),page_number=1,records=(),complete_order_ids=(),evidence='SCHEMA_VERIFIED_FIXTURE')
    with pytest.raises(AdapterError):checked_page(value)
    value['source_snapshot_key']='a'*64
    page=checked_page(value)
    assert page.records==()
