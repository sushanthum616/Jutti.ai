from sqlalchemy.orm import Session

from app.repositories.menu_items import get_menu_items_for_restaurant
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import MenuItemRead


def list_restaurant_menu_items(
    session: Session, restaurant_id: int
) -> list[MenuItemRead] | None:
    # None means a missing restaurant; [] means an existing one with no menu items.
    if get_restaurant_by_id(session, restaurant_id) is None:
        return None
    return [
        MenuItemRead.model_validate(row)
        for row in get_menu_items_for_restaurant(session, restaurant_id)
    ]
