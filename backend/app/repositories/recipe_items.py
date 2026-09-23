from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, RecipeItem


def get_recipe_items_with_ingredient_restaurants(
    session: Session, menu_item_id: int
) -> list[tuple[RecipeItem, int | None]]:
    # The service has checked menu ownership. Read every row for that menu so
    # inconsistent restaurant links cannot silently disappear from the recipe.
    rows = session.execute(
        select(RecipeItem, Ingredient.restaurant_id)
        .outerjoin(Ingredient, RecipeItem.ingredient_id == Ingredient.id)
        .where(RecipeItem.menu_item_id == menu_item_id)
        .order_by(RecipeItem.id)
    )
    return [(recipe_item, restaurant_id) for recipe_item, restaurant_id in rows]
