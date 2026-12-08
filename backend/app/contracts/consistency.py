"""Cross-record Phase A budget guard. No storage, locking, grants or stock effects."""
from typing import Annotated
from pydantic import Field, StrictInt, TypeAdapter

from app.contracts.common import ContractModel, ContractViolation, ResourceId, RestaurantId
from app.contracts.operations import ConnectionSnapshot, ConnectionState, PaymentAllocation
from app.contracts.pos import (
    Feature, ObjectKind, SourceScope, TransactionFact, TransactionStatus,
    object_key, parse_pos_record,
)


class AllocationBudget(ContractModel):
    restaurant_id: RestaurantId
    connection_id: ResourceId
    source_object_key: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    allocated_minor: Annotated[StrictInt, Field(ge=0, le=9223372036854775807)]
    unallocated_minor: Annotated[StrictInt, Field(ge=0, le=9223372036854775807)]
    order_ids: tuple[ResourceId, ...]


def validate_payment_allocation_budget(
    payment: TransactionFact,
    allocations: tuple[PaymentAllocation, ...],
    *, binding: SourceScope,
    expected_connection: ConnectionSnapshot,
    locked_connection: ConnectionSnapshot,
) -> AllocationBudget:
    """Check ALL committed/proposed allocations from one trusted locked snapshot.

    This function cannot prove snapshot completeness, provider authority or that a
    lock was acquired. Future persistence must lock the payment and load every live
    allocation before adding one; checking a caller-selected subset is not safe.
    Unconfirmed reserved allocations count against the budget too. Released/rejected
    proposals are not live allocations and must be excluded through audited state.
    """
    try:
        payment = parse_pos_record(ObjectKind.TRANSACTION, payment,
                                   features=frozenset({Feature.TRANSACTION_STATUS}))
        binding = SourceScope.model_validate(binding)
        expected = ConnectionSnapshot.model_validate(expected_connection)
        locked = ConnectionSnapshot.model_validate(locked_connection)
        if expected != locked or locked.state not in {
                ConnectionState.CONNECTED, ConnectionState.SYNCING, ConnectionState.SYNC_FAILED}:
            raise ContractViolation("stale_allocation_connection")
        if locked.restaurant_id != binding.restaurant_id:
            raise ContractViolation("allocation_scope_mismatch")
        payment_scope = {k: getattr(payment.identity, k) for k in SourceScope.model_fields}
        if payment_scope != binding.model_dump():
            raise ContractViolation("allocation_scope_mismatch")
        if payment.status != TransactionStatus.COMPLETED:
            raise ContractViolation("payment_not_settled")
        if type(allocations) not in {tuple, list} or len(allocations) > 1000:
            raise ContractViolation("allocation_capacity_exceeded")
        allocations = TypeAdapter(tuple[PaymentAllocation, ...]).validate_python(allocations)
        seen = set()
        total = 0
        for allocation in allocations:
            if (allocation.restaurant_id != binding.restaurant_id
                    or allocation.connection_id != locked.connection_id
                    or allocation.transaction_id != payment.identity.external_object_id
                    or allocation.currency != payment.amount.currency):
                raise ContractViolation("allocation_scope_mismatch")
            identity = (allocation.connection_id, allocation.transaction_id, allocation.order_id)
            if identity in seen:
                raise ContractViolation("duplicate_payment_allocation")
            if allocation.amount_minor <= 0:
                raise ContractViolation("allocation_amount_required")
            seen.add(identity)
            total += allocation.amount_minor
        if total > payment.amount.minor_units:
            raise ContractViolation("payment_overallocated")
        return AllocationBudget(
            restaurant_id=binding.restaurant_id, connection_id=locked.connection_id,
            source_object_key=object_key(payment.identity), currency=payment.amount.currency,
            allocated_minor=total, unallocated_minor=payment.amount.minor_units-total,
            order_ids=tuple(sorted(a.order_id for a in allocations)))
    except ContractViolation:
        raise
    except (ValueError, TypeError, AttributeError, KeyError):
        raise ContractViolation("invalid_payment_budget") from None
