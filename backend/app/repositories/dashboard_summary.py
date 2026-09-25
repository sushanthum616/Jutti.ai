"""Complete read rows for the dashboard calculator; no reporting arithmetic."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuItem, Order, OrderItem


def get_dashboard_order_rows(
    session: Session, restaurant_id: int
) -> list[tuple[Order, OrderItem | None, int | None]]:
    # Parent scope only: child ownership filters or inner joins would conceal
    # corrupt links/empty completed orders from the calculator. Keep null
    # completion times and apply the local reporting date in one place.
    rows = session.execute(
        select(Order, OrderItem, MenuItem.restaurant_id)
        .select_from(Order)
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .outerjoin(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .where(Order.restaurant_id == restaurant_id, Order.status == "completed")
        .order_by(Order.id, OrderItem.id)
    )
    return [
        (order, item, menu_restaurant_id)
        for order, item, menu_restaurant_id in rows
    ]
