"""Receipt SQL primitives; reuse the existing stock lock and claim protocol."""

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.models import Inventory
from app.repositories.inventory_opening import (
    claim_opening_operation as claim_receipt_operation,
    get_existing_opening_operation as get_existing_receipt_operation,
    get_operation_movements,
    insert_opening_movement as insert_receipt_movement,
    lock_opening_actor as lock_receipt_actor,
    lock_opening_balances as lock_receipt_balances,
    lock_opening_ingredient as lock_receipt_ingredient,
)


def update_receipt_balance(session: Session, balance_id: int, quantity):
    return session.execute(
        update(Inventory.__table__).where(Inventory.id == balance_id)
        .values(quantity_on_hand=quantity, updated_at=func.clock_timestamp())
        .returning(Inventory.id)
    ).scalar_one()
