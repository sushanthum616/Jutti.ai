from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Inventory


def get_inventory_for_restaurant(session: Session, restaurant_id: int) -> list[Inventory]:
    return list(session.scalars(
        select(Inventory)
        .where(Inventory.restaurant_id == restaurant_id)
        .order_by(Inventory.id)
    ))
