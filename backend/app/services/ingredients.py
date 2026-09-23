from sqlalchemy.orm import Session

from app.repositories.ingredients import get_ingredients_for_restaurant
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import IngredientRead


def list_restaurant_ingredients(
    session: Session, restaurant_id: int
) -> list[IngredientRead] | None:
    # None means a missing restaurant; [] means an existing one with no ingredients.
    if get_restaurant_by_id(session, restaurant_id) is None:
        return None
    return [
        IngredientRead.model_validate(row)
        for row in get_ingredients_for_restaurant(session, restaurant_id)
    ]
