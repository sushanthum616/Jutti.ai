"""Planned-demand calculator and read service; neither changes stock."""

from collections.abc import Iterable
from decimal import Context, Decimal, DecimalException, Inexact, localcontext

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, MenuItem, RecipeItem
from app.repositories.inventory_shortage import (
    get_shortage_inventory_rows, get_shortage_menu_items, get_shortage_recipe_rows,
)
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import IngredientRead, InventoryRead, MenuItemRead, RecipeItemRead
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_shortage import (
    InventoryShortageItem, InventoryShortageRead, InventoryShortageRequest,
)


class InventoryShortageConsistencyError(Exception):
    """Loaded records cannot produce a complete, trustworthy preview."""


class InventoryShortageMenuNotFoundError(Exception):
    """At least one planned menu item was absent from the scoped input."""


def calculate_inventory_shortages(
    restaurant_id: int,
    plan: InventoryShortageRequest,
    menu_items: Iterable[MenuItem],
    recipe_rows: Iterable[tuple[RecipeItem, Ingredient | None]],
    inventory_rows: Iterable[Inventory],
) -> InventoryShortageRead:
    """Expand an explicit menu plan and compare it with saved stock.

    The caller must supply each selected restaurant-scoped menu once, every
    recipe row for those menus (outer-joined to Ingredient), and all inventory
    rows for the required ingredients. Records must be fully loaded; this
    function never queries, creates orders, or changes stock. No stock row means
    unknown, not zero. Missing menus have a distinct error for the later service.

    Reject unexpected, duplicate or inconsistent rows rather than silently
    filtering them. A partially missing recipe or omitted stock record cannot
    be detected here: complete inputs are the caller's responsibility.
    Inactive flags do not alter the calculation or authorize a sale.
    """
    try:
        restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
        # Revalidate internal/model_construct inputs, including nested plan items.
        plan = InventoryShortageRequest.model_validate(plan.model_dump())
        units_by_menu = {item.menu_item_id: item.quantity for item in plan.items}

        # At most 100 Int32 quantities * Numeric(12,4) per ingredient: 40 digits
        # comfortably cover multiplication, summation and subtraction. Trap any
        # inexact arithmetic instead of inheriting/altering the caller's context.
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            menus: set[int] = set()
            for menu in menu_items:
                saved = MenuItemRead.model_validate(menu)
                if (
                    saved.restaurant_id != restaurant_id
                    or saved.id not in units_by_menu
                    or saved.id in menus
                ):
                    raise InventoryShortageConsistencyError()
                menus.add(saved.id)
            if menus != units_by_menu.keys():
                raise InventoryShortageMenuNotFoundError()

            ingredients: dict[int, IngredientRead] = {}
            recipe_ids: set[int] = set()
            recipe_pairs: set[tuple[int, int]] = set()
            covered_menus: set[int] = set()
            totals: dict[int, Decimal] = {}
            for recipe, ingredient in recipe_rows:
                saved_recipe = RecipeItemRead.model_validate(recipe)
                if ingredient is None:
                    raise InventoryShortageConsistencyError()
                saved_ingredient = IngredientRead.model_validate(ingredient)
                pair = (saved_recipe.menu_item_id, saved_recipe.ingredient_id)
                if (
                    saved_recipe.restaurant_id != restaurant_id
                    or saved_recipe.menu_item_id not in menus
                    or saved_ingredient.restaurant_id != restaurant_id
                    or saved_recipe.ingredient_id != saved_ingredient.id
                    or not saved_ingredient.unit.strip()
                    or saved_recipe.id in recipe_ids
                    or pair in recipe_pairs
                ):
                    raise InventoryShortageConsistencyError()
                previous = ingredients.get(saved_ingredient.id)
                if previous is not None and previous != saved_ingredient:
                    raise InventoryShortageConsistencyError()
                ingredients[saved_ingredient.id] = saved_ingredient
                recipe_ids.add(saved_recipe.id)
                recipe_pairs.add(pair)
                covered_menus.add(saved_recipe.menu_item_id)
                amount = units_by_menu[saved_recipe.menu_item_id] * saved_recipe.quantity_required
                totals[saved_ingredient.id] = totals.get(saved_ingredient.id, Decimal("0")) + amount
            if covered_menus != menus:
                raise InventoryShortageConsistencyError()

            stock: dict[int, InventoryRead] = {}
            inventory_ids: set[int] = set()
            for inventory in inventory_rows:
                saved_stock = InventoryRead.model_validate(inventory)
                if (
                    saved_stock.restaurant_id != restaurant_id
                    or saved_stock.ingredient_id not in ingredients
                    or saved_stock.ingredient_id in stock
                    or saved_stock.id in inventory_ids
                ):
                    raise InventoryShortageConsistencyError()
                stock[saved_stock.ingredient_id] = saved_stock
                inventory_ids.add(saved_stock.id)

            results: list[InventoryShortageItem] = []
            for ingredient_id in sorted(totals):
                ingredient = ingredients[ingredient_id]
                required = totals[ingredient_id].quantize(Decimal("0.0001"))
                saved_stock = stock.get(ingredient_id)
                if saved_stock is None:
                    results.append(InventoryShortageItem(
                        ingredient_id=ingredient_id, name=ingredient.name, unit=ingredient.unit,
                        required_quantity=required, quantity_on_hand=None,
                        shortage_quantity=None, stock_updated_at=None, status="unknown_stock",
                    ))
                else:
                    shortage = max(required - saved_stock.quantity_on_hand, Decimal("0"))
                    results.append(InventoryShortageItem(
                        ingredient_id=ingredient_id, name=ingredient.name, unit=ingredient.unit,
                        required_quantity=required, quantity_on_hand=saved_stock.quantity_on_hand,
                        shortage_quantity=shortage.quantize(Decimal("0.0001")),
                        stock_updated_at=saved_stock.updated_at,
                        status="shortage" if shortage > 0 else "sufficient",
                    ))
            return InventoryShortageRead(
                restaurant_id=restaurant_id, items=plan.items,
                calculation_basis="current_recipes_and_saved_stock", ingredients=results,
            )
    except (ValidationError, ValueError, OverflowError, DecimalException):
        # Do not expose stored data or exception messages to the eventual API.
        raise InventoryShortageConsistencyError() from None


def get_inventory_shortages(
    session: Session, restaurant_id: int, plan: InventoryShortageRequest
) -> InventoryShortageRead | None:
    """Load a complete scoped plan and calculate without flushing or committing.

    None means a missing restaurant. Missing planned menus use the calculator's
    distinct not-found error; incomplete recipes and corrupt child links fail.
    Database errors propagate for the future API boundary to handle safely.
    The caller owns session lifetime. Separate reads do not guarantee an atomic
    snapshot under concurrent changes. No inventory is reserved or deducted.
    """
    try:
        restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
        plan = InventoryShortageRequest.model_validate(plan.model_dump())
    except (ValidationError, ValueError):
        raise InventoryShortageConsistencyError() from None

    menu_item_ids = [item.menu_item_id for item in plan.items]
    with session.no_autoflush:
        restaurant = get_restaurant_by_id(session, restaurant_id)
        if restaurant is None:
            return None
        if type(restaurant.id) is not int or restaurant.id != restaurant_id:
            raise InventoryShortageConsistencyError()
        menus = get_shortage_menu_items(session, restaurant_id, menu_item_ids)
        recipes = get_shortage_recipe_rows(session, restaurant_id, menu_item_ids)
        inventory = get_shortage_inventory_rows(session, restaurant_id, menu_item_ids)
        return calculate_inventory_shortages(restaurant_id, plan, menus, recipes, inventory)
