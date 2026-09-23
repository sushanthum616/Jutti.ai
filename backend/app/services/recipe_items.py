from sqlalchemy.orm import Session

from app.repositories.menu_items import get_menu_item_for_restaurant
from app.repositories.recipe_items import get_recipe_items_with_ingredient_restaurants
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import RecipeItemRead


class RecipeRestaurantNotFoundError(Exception):
    """The requested restaurant does not exist."""


class RecipeMenuItemNotFoundError(Exception):
    """The menu item does not exist within the requested restaurant."""


class RecipeConsistencyError(Exception):
    """Stored recipe links do not consistently belong to the requested restaurant."""


def list_menu_item_recipe(
    session: Session, restaurant_id: int, menu_item_id: int
) -> list[RecipeItemRead]:
    if get_restaurant_by_id(session, restaurant_id) is None:
        raise RecipeRestaurantNotFoundError()
    if get_menu_item_for_restaurant(session, restaurant_id, menu_item_id) is None:
        raise RecipeMenuItemNotFoundError()
    rows = get_recipe_items_with_ingredient_restaurants(session, menu_item_id)
    # Validate the complete set before producing a response, not a partial recipe.
    if any(
        row.restaurant_id != restaurant_id
        or ingredient_restaurant_id != restaurant_id
        for row, ingredient_restaurant_id in rows
    ):
        raise RecipeConsistencyError()
    return [RecipeItemRead.model_validate(row) for row, _ in rows]
