from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient


def get_ingredients_for_restaurant(session: Session, restaurant_id: int) -> list[Ingredient]:
    return list(session.scalars(
        select(Ingredient)
        .where(Ingredient.restaurant_id == restaurant_id)
        .order_by(Ingredient.id)
    ))
