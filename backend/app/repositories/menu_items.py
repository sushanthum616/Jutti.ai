from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuItem


def get_menu_items_for_restaurant(session: Session, restaurant_id: int) -> list[MenuItem]:
    return list(session.scalars(
        select(MenuItem)
        .where(MenuItem.restaurant_id == restaurant_id)
        .order_by(MenuItem.id)
    ))
