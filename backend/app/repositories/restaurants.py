from sqlalchemy import delete, select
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


def delete_restaurant_by_id(session: Session, restaurant_id: int) -> bool:
    # One statement avoids a separate existence check racing with deletion.
    deleted_id = session.execute(
        delete(Restaurant)
        .where(Restaurant.id == restaurant_id)
        .returning(Restaurant.id)
    ).scalar_one_or_none()
    return deleted_id is not None
