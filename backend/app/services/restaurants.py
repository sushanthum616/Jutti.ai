from sqlalchemy.orm import Session

from app.repositories.restaurants import (
    add_restaurant,
    get_restaurant_by_id,
    get_restaurants,
)
from app.schemas import RestaurantCreate, RestaurantRead


def create_restaurant(session: Session, payload: RestaurantCreate) -> RestaurantRead:
    with session.begin():
        restaurant = add_restaurant(session, **payload.model_dump())
        # Validate the response before commit; capture generated fields without
        # needing another database read after a successful commit.
        result = RestaurantRead.model_validate(restaurant)
    return result


def list_restaurants(session: Session) -> list[RestaurantRead]:
    return [RestaurantRead.model_validate(row) for row in get_restaurants(session)]


def get_restaurant(session: Session, restaurant_id: int) -> RestaurantRead | None:
    restaurant = get_restaurant_by_id(session, restaurant_id)
    if restaurant is None:
        return None
    return RestaurantRead.model_validate(restaurant)
