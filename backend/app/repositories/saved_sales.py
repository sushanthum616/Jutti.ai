"""Bounded snapshot reads with visible broken children; no revenue arithmetic."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuItem, Order, OrderItem


def incomplete_completed_order(session: Session, restaurant_id: int) -> bool:
    statement = select(Order.id).where(
        Order.restaurant_id == restaurant_id,
        Order.status == "completed", Order.completed_at.is_(None),
    ).limit(1)
    return session.scalar(statement) is not None


def get_saved_sales_rows(session: Session, restaurant_id: int, start_utc, end_utc, *, row_limit: int):
    # Child/menu scope predicates would conceal corrupt links and partial sales.
    statement = (
        select(Order, OrderItem, MenuItem.restaurant_id)
        .select_from(Order)
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .outerjoin(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .where(Order.restaurant_id == restaurant_id, Order.status == "completed",
               Order.completed_at >= start_utc, Order.completed_at < end_utc)
        .order_by(Order.id, OrderItem.id)
        .limit(row_limit + 1)
    )
    return list(session.execute(statement).tuples())
