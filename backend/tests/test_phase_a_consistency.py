from copy import deepcopy
import json
from pathlib import Path
import pytest
from app.contracts.common import ContractViolation
from app.contracts.consistency import validate_payment_allocation_budget
from app.contracts.operations import ConnectionSnapshot, PaymentAllocation
from app.contracts.pos import Feature, SourceScope, parse_pos_record

DATA=json.loads((Path(__file__).parent/'fixtures/phase_a_pos_records.json').read_text())


def payment():
    return parse_pos_record('transaction_fact',deepcopy(DATA['transaction_fact']),features=frozenset({Feature.TRANSACTION_STATUS}))


def connection(**changes):
    data=dict(restaurant_id=1,connection_id=7,generation=3,state_version=8,state='CONNECTED');data.update(changes)
    return ConnectionSnapshot.model_validate(data)


def allocation(order_id=1,amount=600,**changes):
    data=dict(restaurant_id=1,connection_id=7,transaction_id='transaction-demo',order_id=order_id,currency='USD',amount_minor=amount,confirmed=True,basis='EXACT_SOURCE_REFERENCE');data.update(changes)
    return PaymentAllocation.model_validate(data)


def check(rows,**changes):
    params=dict(binding=SourceScope.model_validate(DATA['sync_metadata']['scope']),expected_connection=connection(),locked_connection=connection());params.update(changes)
    return validate_payment_allocation_budget(payment(),rows,**params)


def test_one_payment_can_cover_two_orders_without_exceeding_total():
    result=check((allocation(),allocation(2)))
    assert result.allocated_minor==1200 and result.unallocated_minor==0
    assert result.order_ids==(1,2)


def test_partial_allocation_preserves_remaining_budget():
    assert check((allocation(amount=500),)).unallocated_minor==700


def test_other_orders_and_unconfirmed_reservations_consume_budget():
    with pytest.raises(ContractViolation,match='payment_overallocated'):
        check((allocation(amount=700),allocation(2,600,confirmed=False)))


def test_duplicate_allocation_is_not_another_share_of_the_payment():
    with pytest.raises(ContractViolation,match='duplicate_payment_allocation'):
        check((allocation(),allocation()))


@pytest.mark.parametrize('changes',[{'restaurant_id':2},{'connection_id':8},{'transaction_id':'other'},{'currency':'CAD'}])
def test_foreign_scope_cannot_spend_this_payment(changes):
    with pytest.raises(ContractViolation,match='allocation_scope_mismatch'):
        check((allocation(**changes),))


@pytest.mark.parametrize('changes',[{'generation':4},{'state_version':9},{'state':'DISCONNECTED'},{'restaurant_id':2}])
def test_stale_or_disconnected_work_cannot_allocate(changes):
    with pytest.raises(ContractViolation):check((allocation(),),locked_connection=connection(**changes))


def test_external_merchant_location_environment_must_match_binding():
    for key,value in [('external_merchant_id','other'),('external_location_id','other'),('restaurant_id',2)]:
        data=deepcopy(DATA['sync_metadata']['scope']);data[key]=value
        with pytest.raises(ContractViolation,match='allocation_scope_mismatch'):
            check((allocation(),),binding=SourceScope.model_validate(data))


def test_unsettled_payment_does_not_prove_allocatable_revenue():
    data=deepcopy(DATA['transaction_fact']);data['status']='pending'
    p=parse_pos_record('transaction_fact',data,features=frozenset({Feature.TRANSACTION_STATUS}))
    with pytest.raises(ContractViolation,match='payment_not_settled'):
        validate_payment_allocation_budget(p,(allocation(),),binding=SourceScope.model_validate(DATA['sync_metadata']['scope']),expected_connection=connection(),locked_connection=connection())


def test_empty_budget_zero_amount_and_capacity():
    assert check(()).unallocated_minor==1200
    with pytest.raises(ContractViolation,match='allocation_amount_required'):check((allocation(amount=0),))
    with pytest.raises(ContractViolation,match='allocation_capacity_exceeded'):check(tuple(allocation(i+1,1) for i in range(1001)))


def test_forged_allocation_is_revalidated():
    bad=allocation().model_copy(update={'amount_minor':True})
    with pytest.raises(ContractViolation,match='invalid_payment_budget'):check((bad,))
