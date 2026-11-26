"""One tenant predicate and bounded keyset query; no external POS identity mapping."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Order


def get_saved_order_rows(session: Session, restaurant_id: int, *, limit: int,
                         before_order_id: int | None):
    statement = select(
        Order.id, Order.restaurant_id, Order.status, Order.created_at, Order.completed_at,
    ).where(Order.restaurant_id == restaurant_id)
    if before_order_id is not None:
        statement = statement.where(Order.id < before_order_id)
    return list(session.execute(statement.order_by(Order.id.desc()).limit(limit + 1).execution_options(autoflush=False)).mappings())
