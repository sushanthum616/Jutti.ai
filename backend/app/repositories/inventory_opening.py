"""SQL primitives for the internal opening transaction; the service owns commit."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, InventoryMovement, InventoryOperation, User


def lock_opening_actor(session: Session, actor_id: int):
    return session.execute(
        select(User.__table__).where(User.id == actor_id).with_for_update(read=True)
    ).mappings().one_or_none()


def claim_opening_operation(session: Session, **values):
    return session.execute(
        insert(InventoryOperation).values(**values)
        .on_conflict_do_nothing(constraint="uq_inventory_operations_restaurant_idempotency")
        .returning(*InventoryOperation.__table__.c)
    ).mappings().one_or_none()


def get_existing_opening_operation(session: Session, restaurant_id: int, key):
    return session.execute(
        select(InventoryOperation.__table__).where(
            InventoryOperation.restaurant_id == restaurant_id,
            InventoryOperation.idempotency_key == key,
        ).with_for_update(read=True)
    ).mappings().one_or_none()


def get_operation_movements(session: Session, operation_id: int):
    # Inspect all children; never hide an inconsistent child with a tenant filter.
    return list(session.execute(
        select(InventoryMovement.__table__).where(
            InventoryMovement.operation_id == operation_id,
        ).order_by(InventoryMovement.id).with_for_update(read=True)
    ).mappings())


def lock_opening_ingredient(session: Session, ingredient_id: int):
    return session.execute(
        select(Ingredient.__table__).where(Ingredient.id == ingredient_id).with_for_update()
    ).mappings().one_or_none()


def lock_opening_balances(session: Session, ingredient_id: int):
    # Existing Inventory has only ordinary FKs. Detect cross-restaurant rows.
    return list(session.execute(
        select(Inventory.__table__).where(Inventory.ingredient_id == ingredient_id)
        .order_by(Inventory.id).with_for_update()
    ).mappings())


def ingredient_has_movements(session: Session, ingredient_id: int) -> bool:
    return session.scalar(
        select(InventoryMovement.id).where(InventoryMovement.ingredient_id == ingredient_id).limit(1)
    ) is not None


def insert_opening_movement(session: Session, **values) -> int:
    return session.scalar(
        insert(InventoryMovement).values(**values).returning(InventoryMovement.id)
    )
