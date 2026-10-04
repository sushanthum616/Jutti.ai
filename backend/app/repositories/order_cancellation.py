"""Cancellation-only SQL; the service owns the transaction and lock ordering."""

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.models import InventoryOperation, MenuItem, Order, OrderCancellation
from app.repositories.inventory_opening import lock_opening_actor as lock_cancellation_actor
from app.repositories.order_completion import (
    get_completion_items as get_cancellation_items,
    get_completion_order as get_cancellation_order,
)


def lock_cancellation_menu(session, menu_id):
    return session.execute(
        select(MenuItem.__table__).where(MenuItem.id == menu_id).with_for_update(read=True)
    ).mappings().one_or_none()


def get_order_cancellations(session, order_id):
    # Global order ID deliberately exposes inconsistent foreign-scoped evidence.
    return list(session.execute(
        select(OrderCancellation.__table__).where(OrderCancellation.order_id == order_id)
        .order_by(OrderCancellation.id)
    ).mappings())


def get_existing_cancellation(session, restaurant_id, key):
    # Immutable evidence needs no lock, and never locks another Order parent.
    return session.execute(select(OrderCancellation.__table__).where(
        OrderCancellation.restaurant_id == restaurant_id,
        OrderCancellation.idempotency_key == key,
    )).mappings().one_or_none()


def order_has_stock_history(session, order_id):
    # Any committed order-linked operation is history, regardless of tenant/kind.
    # Never lock stock rows: a pending completion claim may wait on our Order.
    return session.scalar(select(InventoryOperation.id).where(
        InventoryOperation.order_id == order_id,
    ).limit(1)) is not None


def claim_cancellation(session, **values):
    return session.execute(
        insert(OrderCancellation).values(**values).on_conflict_do_nothing()
        .returning(*OrderCancellation.__table__.c)
    ).mappings().one_or_none()


def mark_order_cancelled(session, order_id):
    rows = session.execute(update(Order.__table__).where(
        Order.id == order_id, Order.status == "open", Order.completed_at.is_(None),
    ).values(status="cancelled").returning(Order.id)).all()
    return len(rows)
