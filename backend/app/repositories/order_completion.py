"""Order-completion SQL; the internal service owns commit and lock ordering."""

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.models import InventoryOperation, MenuItem, Order, OrderItem, RecipeItem
from app.repositories.inventory_opening import (
    get_existing_opening_operation as get_existing_completion_operation,
    get_operation_movements,
    insert_opening_movement as insert_completion_movement,
    lock_opening_actor as lock_completion_actor,
    lock_opening_balances as lock_completion_balances,
    lock_opening_ingredient as lock_completion_ingredient,
)
from app.repositories.inventory_receipt import update_receipt_balance as update_completion_balance


def get_completion_order(session, order_id, *, lock=False):
    query = select(Order.__table__).where(Order.id == order_id)
    if lock:
        # Compatible with the operation FK's KEY SHARE lock; serialize order
        # transitions without competing lock upgrades during concurrent claims.
        query = query.with_for_update(key_share=True)
    return session.execute(query).mappings().one_or_none()


def claim_completion_operation(session, **values):
    # Either the scoped retry key or the partial per-order uniqueness may win.
    return session.execute(
        insert(InventoryOperation).values(**values).on_conflict_do_nothing()
        .returning(*InventoryOperation.__table__.c)
    ).mappings().one_or_none()


def order_has_consumption(session, restaurant_id, order_id):
    return session.scalar(select(InventoryOperation.id).where(
        InventoryOperation.restaurant_id == restaurant_id,
        InventoryOperation.order_id == order_id,
        InventoryOperation.kind == "order_consumption",
    ).limit(1)) is not None


def completion_has_reversal(session, operation_id):
    return session.scalar(select(InventoryOperation.id).where(
        InventoryOperation.reverses_operation_id == operation_id,
    ).limit(1)) is not None


def get_completion_items(session, order_id):
    return list(session.execute(
        select(OrderItem.__table__).where(OrderItem.order_id == order_id).order_by(OrderItem.id)
    ).mappings())


def lock_completion_menu(session, menu_id):
    return session.execute(
        select(MenuItem.__table__).where(MenuItem.id == menu_id).with_for_update()
    ).mappings().one_or_none()


def get_completion_recipes(session, menu_ids):
    # No restaurant filter: the calculator must see and reject bad child scope.
    return list(session.execute(
        select(RecipeItem.__table__).where(RecipeItem.menu_item_id.in_(menu_ids))
        .order_by(RecipeItem.id)
    ).mappings())


def mark_order_completed(session, order_id):
    return session.execute(
        update(Order.__table__).where(
            Order.id == order_id, Order.status == "open", Order.completed_at.is_(None),
        ).values(status="completed", completed_at=func.clock_timestamp())
        .returning(Order.completed_at)
    ).scalar_one()
