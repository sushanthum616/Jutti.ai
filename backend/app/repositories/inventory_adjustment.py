"""Adjustment SQL primitives; retain the existing stock writer lock protocol."""

from app.repositories.inventory_opening import (
    claim_opening_operation as claim_adjustment_operation,
    get_existing_opening_operation as get_existing_adjustment_operation,
    get_operation_movements,
    insert_opening_movement as insert_adjustment_movement,
    lock_opening_actor as lock_adjustment_actor,
    lock_opening_balances as lock_adjustment_balances,
    lock_opening_ingredient as lock_adjustment_ingredient,
)
from app.repositories.inventory_receipt import update_receipt_balance as update_adjustment_balance
