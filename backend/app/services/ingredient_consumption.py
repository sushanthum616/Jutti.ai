"""Estimate completed-order ingredient usage using current recipes.

The calculator performs no queries; the read service only loads inputs. Neither
updates stock. Current recipes cannot reconstruct historical consumption.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.models import Ingredient, Order, OrderItem, RecipeItem, Restaurant
from app.repositories.dashboard_summary import get_dashboard_order_rows
from app.repositories.ingredient_consumption import get_consumption_recipe_rows
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import DashboardSummaryQuery, IngredientRead, OrderItemRead, OrderRead, RecipeItemRead
from app.schemas.ingredient_consumption import IngredientConsumptionRead
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.restaurant import RestaurantTimezone


class IngredientConsumptionConsistencyError(Exception):
    """Loaded records cannot produce a complete, trustworthy usage estimate."""


@dataclass(frozen=True)
class IngredientConsumption:
    ingredient_id: int
    name: str
    unit: str
    estimated_quantity: Decimal


def calculate_ingredient_consumption(
    restaurant: Restaurant,
    period: DashboardSummaryQuery,
    order_rows: Iterable[tuple[Order, OrderItem | None, int | None]],
    recipe_rows: Iterable[tuple[RecipeItem, Ingredient | None]],
) -> list[IngredientConsumption]:
    """Return positive usage by ingredient ID, in each ingredient's saved unit.

    Use the dashboard's inclusive local-date rules. The caller must supply all
    completed orders for the restaurant (including null completion times), every
    item of qualifying orders, and each current recipe row once for sold menu
    items. The third order-row value is the joined menu's restaurant ID. Preserve
    missing item/menu/ingredient links with outer joins; do not filter bad children.

    Inactive menus/ingredients still contribute. No qualifying sales returns [].
    A sold menu without a recipe fails, rather than implying zero ingredient use.
    Partial missing recipe rows cannot be detected: complete input is required.
    """
    try:
        restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant.id)
        reporting_zone = ZoneInfo(
            TypeAdapter(RestaurantTimezone).validate_python(restaurant.timezone)
        )
        # Revalidate even an internally constructed period; never shift input dates.
        period = DashboardSummaryQuery.model_validate(period.model_dump())
        orders: dict[int, OrderRead] = {}
        item_ids: set[int] = set()
        units_by_menu: dict[int, int] = {}

        for order, item, menu_restaurant_id in order_rows:
            if order.restaurant_id != restaurant_id:
                continue
            saved_order = OrderRead.model_validate(order)
            if saved_order.status != "completed":
                continue
            if saved_order.completed_at is None:
                raise IngredientConsumptionConsistencyError()
            previous = orders.get(saved_order.id)
            if previous is not None and previous != saved_order:
                raise IngredientConsumptionConsistencyError()
            orders[saved_order.id] = saved_order
            local_date = saved_order.completed_at.astimezone(reporting_zone).date()
            if not period.start_date <= local_date <= period.end_date:
                continue
            if item is None:
                raise IngredientConsumptionConsistencyError()
            saved_item = OrderItemRead.model_validate(item)
            if (
                saved_item.restaurant_id != restaurant_id
                or saved_item.order_id != saved_order.id
                or type(menu_restaurant_id) is not int
                or menu_restaurant_id != restaurant_id
                or saved_item.id in item_ids
            ):
                raise IngredientConsumptionConsistencyError()
            item_ids.add(saved_item.id)
            units_by_menu[saved_item.menu_item_id] = (
                units_by_menu.get(saved_item.menu_item_id, 0) + saved_item.quantity
            )

        ingredients: dict[int, IngredientRead] = {}
        recipe_ids: set[int] = set()
        recipe_pairs: set[tuple[int, int]] = set()
        covered_menus: set[int] = set()
        totals: dict[int, Decimal] = {}
        # Int32 item IDs/quantities and Numeric(12,4) recipe quantities bound
        # each ingredient total below 40 significant digits. Never use floats or
        # the caller's Decimal context; fail instead of silently losing precision.
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            for recipe, ingredient in recipe_rows:
                if recipe.menu_item_id not in units_by_menu:
                    continue
                saved_recipe = RecipeItemRead.model_validate(recipe)
                if ingredient is None:
                    raise IngredientConsumptionConsistencyError()
                saved_ingredient = IngredientRead.model_validate(ingredient)
                pair = (saved_recipe.menu_item_id, saved_recipe.ingredient_id)
                if (
                    saved_recipe.restaurant_id != restaurant_id
                    or saved_ingredient.restaurant_id != restaurant_id
                    or saved_recipe.ingredient_id != saved_ingredient.id
                    or not saved_ingredient.unit.strip()
                    or saved_recipe.id in recipe_ids
                    or pair in recipe_pairs
                ):
                    raise IngredientConsumptionConsistencyError()
                previous_ingredient = ingredients.get(saved_ingredient.id)
                if previous_ingredient is not None and previous_ingredient != saved_ingredient:
                    raise IngredientConsumptionConsistencyError()
                ingredients[saved_ingredient.id] = saved_ingredient
                recipe_ids.add(saved_recipe.id)
                recipe_pairs.add(pair)
                covered_menus.add(saved_recipe.menu_item_id)
                amount = units_by_menu[saved_recipe.menu_item_id] * saved_recipe.quantity_required
                totals[saved_ingredient.id] = totals.get(saved_ingredient.id, Decimal("0")) + amount

            if covered_menus != units_by_menu.keys():
                raise IngredientConsumptionConsistencyError()
            return [
                IngredientConsumption(
                    ingredient_id=ingredient_id,
                    name=ingredients[ingredient_id].name,
                    unit=ingredients[ingredient_id].unit,
                    estimated_quantity=totals[ingredient_id].quantize(Decimal("0.0001")),
                )
                for ingredient_id in sorted(totals)
            ]
    except (ValidationError, ValueError, OverflowError, DecimalException):
        # No stored values or exception messages escape in a consistency error.
        raise IngredientConsumptionConsistencyError() from None


def get_ingredient_consumption(
    session: Session, restaurant_id: int, period: DashboardSummaryQuery
) -> IngredientConsumptionRead | None:
    """Load inputs and estimate usage; None means only a missing restaurant.

    Reuse the dashboard's complete order-row query without changing its contract.
    A missing recipe or inconsistent link fails; an empty period has ingredients=[].
    Reads suppress autoflush and never commit, repair records or update stock.
    Separate reads do not promise a transaction-wide snapshot under concurrent
    changes. The caller owns session lifetime and database-error handling.
    """
    with session.no_autoflush:
        restaurant = get_restaurant_by_id(session, restaurant_id)
        if restaurant is None:
            return None
        order_rows = get_dashboard_order_rows(session, restaurant_id)
        recipe_rows = (
            get_consumption_recipe_rows(session, restaurant_id) if order_rows else []
        )
        ingredients = calculate_ingredient_consumption(restaurant, period, order_rows, recipe_rows)
        try:
            return IngredientConsumptionRead(
                restaurant_id=restaurant.id,
                timezone=restaurant.timezone,
                **period.model_dump(),
                calculation_basis="current_recipes",
                ingredients=ingredients,
            )
        except ValidationError:
            raise IngredientConsumptionConsistencyError() from None
