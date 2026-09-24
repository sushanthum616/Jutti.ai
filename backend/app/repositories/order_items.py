from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuItem, OrderItem


def get_order_items_with_menu_restaurants(
    session: Session, order_id: int
) -> list[tuple[OrderItem, int | None]]:
    # The service has checked order ownership. Read every row for that order so
    # inconsistent restaurant links cannot silently disappear from the item list.
    rows = session.execute(
        select(OrderItem, MenuItem.restaurant_id)
        .outerjoin(MenuItem, OrderItem.menu_item_id == MenuItem.id)
        .where(OrderItem.order_id == order_id)
        .order_by(OrderItem.id)
    )
    return [(order_item, restaurant_id) for order_item, restaurant_id in rows]
