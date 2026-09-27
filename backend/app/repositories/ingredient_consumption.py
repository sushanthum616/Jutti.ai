"""Read complete current recipes for menu items on completed restaurant orders."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, Order, OrderItem, RecipeItem


def get_consumption_recipe_rows(
    session: Session, restaurant_id: int
) -> list[tuple[RecipeItem, Ingredient | None]]:
    # Scope through the owning order, not child restaurant IDs: filtering bad
    # children here would hide inconsistencies from the calculator. IN avoids
    # multiplying recipe rows when the same menu item appears on several lines.
    sold_menus = (
        select(OrderItem.menu_item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.restaurant_id == restaurant_id, Order.status == "completed")
    )
    rows = session.execute(
        select(RecipeItem, Ingredient)
        .outerjoin(Ingredient, Ingredient.id == RecipeItem.ingredient_id)
        .where(RecipeItem.menu_item_id.in_(sold_menus))
        .order_by(RecipeItem.menu_item_id, RecipeItem.id)
    )
    return [(recipe, ingredient) for recipe, ingredient in rows]
