"""SQL primitives for non-order reversals; the service owns the transaction."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.models import InventoryOperation
from app.repositories.inventory_opening import (
    get_existing_opening_operation as get_existing_reversal_operation,
    get_operation_movements,
    insert_opening_movement as insert_reversal_movement,
    lock_opening_actor as lock_reversal_actor,
    lock_opening_balances as lock_reversal_balances,
    lock_opening_ingredient as lock_reversal_ingredient,
)
from app.repositories.inventory_receipt import update_receipt_balance as update_reversal_balance


def get_original_operation(session, operation_id, *, lock=False):
    query = select(InventoryOperation.__table__).where(InventoryOperation.id == operation_id)
    if lock:
        # FOR NO KEY UPDATE serializes review without conflicting with FK KEY
        # SHARE locks acquired when inserting the reversal reference.
        query = query.with_for_update(key_share=True)
    return session.execute(query).mappings().one_or_none()


def claim_reversal_operation(session, **values):
    # Both scoped key and scoped original-reversal uniqueness can conflict.
    # DO NOTHING keeps the transaction usable; the service identifies the cause.
    return session.execute(
        insert(InventoryOperation).values(**values).on_conflict_do_nothing()
        .returning(*InventoryOperation.__table__.c)
    ).mappings().one_or_none()


def original_has_reversal(session, restaurant_id, original_id):
    return session.scalar(select(InventoryOperation.id).where(
        InventoryOperation.restaurant_id == restaurant_id,
        InventoryOperation.reverses_operation_id == original_id,
    ).limit(1)) is not None
