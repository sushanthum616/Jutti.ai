"""Bulk reads for a restaurant's planned-demand preview; no persistence."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, MenuItem, RecipeItem


def _planned_menu_ids(restaurant_id: int, menu_item_ids: list[int]):
    return select(MenuItem.id).where(
        MenuItem.restaurant_id == restaurant_id,
        MenuItem.id.in_(menu_item_ids),
    )


def get_shortage_menu_items(
    session: Session, restaurant_id: int, menu_item_ids: list[int]
) -> list[MenuItem]:
    return list(session.scalars(
        select(MenuItem)
        .where(MenuItem.id.in_(_planned_menu_ids(restaurant_id, menu_item_ids)))
        .order_by(MenuItem.id)
    ))


def get_shortage_recipe_rows(
    session: Session, restaurant_id: int, menu_item_ids: list[int]
) -> list[tuple[RecipeItem, Ingredient | None]]:
    # Scope through the parent menu. Do not hide inconsistent recipe ownership
    # or missing/wrong-restaurant ingredients with child filters or inner joins.
    rows = session.execute(
        select(RecipeItem, Ingredient)
        .outerjoin(Ingredient, Ingredient.id == RecipeItem.ingredient_id)
        .where(RecipeItem.menu_item_id.in_(_planned_menu_ids(restaurant_id, menu_item_ids)))
        .order_by(RecipeItem.menu_item_id, RecipeItem.id)
    )
    return [(recipe, ingredient) for recipe, ingredient in rows]


def get_shortage_inventory_rows(
    session: Session, restaurant_id: int, menu_item_ids: list[int]
) -> list[Inventory]:
    required_ingredients = select(RecipeItem.ingredient_id).where(
        RecipeItem.menu_item_id.in_(_planned_menu_ids(restaurant_id, menu_item_ids))
    )
    # IN avoids multiplying stock when an ingredient appears in multiple recipes.
    # Ingredient IDs are global. Include ALL balances pointing at those IDs:
    # filtering Inventory.restaurant_id would disguise corrupt links as no stock.
    return list(session.scalars(
        select(Inventory)
        .where(Inventory.ingredient_id.in_(required_ingredients))
        .order_by(Inventory.ingredient_id, Inventory.id)
    ))
