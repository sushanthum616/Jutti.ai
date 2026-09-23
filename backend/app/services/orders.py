from sqlalchemy.orm import Session

from app.repositories.orders import get_orders_for_restaurant
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import OrderRead


def list_restaurant_orders(
    session: Session, restaurant_id: int
) -> list[OrderRead] | None:
    # None means a missing restaurant; [] means an existing one with no orders.
    if get_restaurant_by_id(session, restaurant_id) is None:
        return None
    return [
        OrderRead.model_validate(row)
        for row in get_orders_for_restaurant(session, restaurant_id)
    ]
