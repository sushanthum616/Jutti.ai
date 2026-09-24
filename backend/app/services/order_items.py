from sqlalchemy.orm import Session

from app.repositories.order_items import get_order_items_with_menu_restaurants
from app.repositories.orders import get_order_for_restaurant
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import OrderItemRead


class OrderItemRestaurantNotFoundError(Exception):
    """The requested restaurant does not exist."""


class OrderItemOrderNotFoundError(Exception):
    """The order does not exist within the requested restaurant."""


class OrderItemConsistencyError(Exception):
    """Stored order-item links do not consistently belong to the requested restaurant."""


def list_order_items(
    session: Session, restaurant_id: int, order_id: int
) -> list[OrderItemRead]:
    if get_restaurant_by_id(session, restaurant_id) is None:
        raise OrderItemRestaurantNotFoundError()
    if get_order_for_restaurant(session, restaurant_id, order_id) is None:
        raise OrderItemOrderNotFoundError()
    rows = get_order_items_with_menu_restaurants(session, order_id)
    # Validate the complete set before producing a response, not a partial order-item list.
    if any(
        row.restaurant_id != restaurant_id
        or menu_restaurant_id != restaurant_id
        for row, menu_restaurant_id in rows
    ):
        raise OrderItemConsistencyError()
    return [OrderItemRead.model_validate(row) for row, _ in rows]
