"""Complete single-ingredient reads; caller supplies a consistent snapshot."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, InventoryMovement, InventoryOperation


def load_inventory_reconciliation(session: Session, ingredient_id: int):
    ingredient = session.execute(
        select(Ingredient.__table__).where(Ingredient.id == ingredient_id)
    ).mappings().one_or_none()
    # IDs are global: inspect all child links rather than hide bad ownership.
    balances = list(session.execute(
        select(Inventory.__table__).where(Inventory.ingredient_id == ingredient_id)
        .order_by(Inventory.id)
    ).mappings())
    movements = list(session.execute(
        select(InventoryMovement.__table__).where(InventoryMovement.ingredient_id == ingredient_id)
        .order_by(InventoryMovement.id)
    ).mappings())
    operation_ids = select(InventoryMovement.operation_id).where(
        InventoryMovement.ingredient_id == ingredient_id
    )
    operations = list(session.execute(
        select(InventoryOperation.__table__).where(InventoryOperation.id.in_(operation_ids))
        .order_by(InventoryOperation.id)
    ).mappings())
    return ingredient, balances, movements, operations
