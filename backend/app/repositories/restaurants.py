from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Restaurant


def add_restaurant(
    session: Session, *, name: str, currency: str, timezone: str
) -> Restaurant:
    restaurant = Restaurant(name=name, currency=currency, timezone=timezone)
    session.add(restaurant)
    session.flush()
    return restaurant


def get_restaurants(session: Session) -> list[Restaurant]:
    return list(session.scalars(select(Restaurant).order_by(Restaurant.id)))


def get_restaurant_by_id(session: Session, restaurant_id: int) -> Restaurant | None:
    return session.get(Restaurant, restaurant_id)


def update_restaurant_fields(
    session: Session, restaurant: Restaurant, changes: dict[str, str]
) -> Restaurant:
    for field, value in changes.items():
        setattr(restaurant, field, value)
    session.flush()
    return restaurant
