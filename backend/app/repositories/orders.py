from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Order


def get_orders_for_restaurant(session: Session, restaurant_id: int) -> list[Order]:
    return list(session.scalars(
        select(Order)
        .where(Order.restaurant_id == restaurant_id)
        .order_by(Order.id)
    ))


def get_order_for_restaurant(
    session: Session, restaurant_id: int, order_id: int
) -> Order | None:
    return session.scalar(select(Order).where(
        Order.id == order_id,
        Order.restaurant_id == restaurant_id,
    ))
