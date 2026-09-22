from sqlalchemy.orm import Session

from app.repositories.inventory import get_inventory_for_restaurant
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import InventoryRead


def list_restaurant_inventory(
    session: Session, restaurant_id: int
) -> list[InventoryRead] | None:
    # None means a missing restaurant; an empty list is an existing one with no balances.
    if get_restaurant_by_id(session, restaurant_id) is None:
        return None
    return [
        InventoryRead.model_validate(row)
        for row in get_inventory_for_restaurant(session, restaurant_id)
    ]
