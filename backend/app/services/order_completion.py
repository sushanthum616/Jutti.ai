"""Pure requirements for new order completion; no database reads or writes."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, Inexact, localcontext

from pydantic import BaseModel, TypeAdapter, ValidationError

from app.schemas import IngredientRead, MenuItemRead, OrderItemRead, OrderRead, RecipeItemRead
from app.schemas.ingredient import IngredientIdentifier


class OrderCompletionError(Exception):
    """Safe rejection code; never expose saved records or validation details."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class OrderIngredientRequirement:
    """One exact positive requirement in the ingredient's saved canonical unit."""

    ingredient_id: int
    unit: str
    quantity_required: Decimal


def _validate_record(schema: type[BaseModel], record: Mapping[str, object]):
    # Require loaded mappings, not ORM objects that could lazily query. Copy raw
    # fields through validation; existing model instances cannot bypass checks.
    if not isinstance(record, Mapping):
        raise ValueError("Loaded record mapping required")
    return schema.model_validate(dict(record))


def calculate_order_requirements(
    restaurant_id: int,
    order: Mapping[str, object],
    order_items: Iterable[Mapping[str, object]],
    menu_items: Iterable[Mapping[str, object]],
    recipe_rows: Iterable[tuple[Mapping[str, object], Mapping[str, object] | None]],
) -> tuple[OrderIngredientRequirement, ...]:
    """Calculate a new completion's full requirements from locked-input snapshots.

    The future caller must supply the intended order, all its lines, each
    referenced menu once and every current recipe row joined to its ingredient.
    Do not scope-filter away inconsistent children. Complete inputs and compatible
    order/menu/ingredient locks are caller responsibilities; this function cannot
    detect an omitted line or a partially omitted recipe.

    This is not for replay: retries must use saved movements. It validates neither
    actor eligibility nor stock/ledger readiness, and never completes an order.
    """
    try:
        restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
        # Keep validation and arithmetic independent of the caller's Decimal
        # context. Int32 line IDs/quantities and Numeric(12,4) recipe quantities
        # fit within 40 significant digits; reject any inexact operation.
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            saved_order = _validate_record(OrderRead, order)
            if saved_order.restaurant_id != restaurant_id:
                raise OrderCompletionError("order_scope_mismatch")
            if saved_order.status != "open" or saved_order.completed_at is not None:
                raise OrderCompletionError("order_not_open")

            line_ids: set[int] = set()
            units_by_menu: dict[int, int] = {}
            for item in order_items:
                line = _validate_record(OrderItemRead, item)
                if (
                    line.restaurant_id != restaurant_id
                    or line.order_id != saved_order.id or line.id in line_ids
                ):
                    raise OrderCompletionError("order_items_inconsistent")
                line_ids.add(line.id)
                units_by_menu[line.menu_item_id] = units_by_menu.get(line.menu_item_id, 0) + line.quantity
            if not line_ids:
                raise OrderCompletionError("empty_order")

            menus: set[int] = set()
            for menu in menu_items:
                saved = _validate_record(MenuItemRead, menu)
                if (
                    saved.restaurant_id != restaurant_id
                    or saved.id not in units_by_menu or saved.id in menus
                ):
                    raise OrderCompletionError("menu_items_inconsistent")
                if not saved.is_active:
                    raise OrderCompletionError("menu_inactive")
                menus.add(saved.id)
            if menus != units_by_menu.keys():
                raise OrderCompletionError("menu_not_found")

            ingredients: dict[int, IngredientRead] = {}
            recipe_ids: set[int] = set()
            pairs: set[tuple[int, int]] = set()
            covered_menus: set[int] = set()
            totals: dict[int, Decimal] = {}
            for recipe, ingredient in recipe_rows:
                saved_recipe = _validate_record(RecipeItemRead, recipe)
                if ingredient is None:
                    raise OrderCompletionError("ingredient_not_found")
                saved_ingredient = _validate_record(IngredientRead, ingredient)
                pair = (saved_recipe.menu_item_id, saved_recipe.ingredient_id)
                if (
                    saved_recipe.restaurant_id != restaurant_id
                    or saved_recipe.menu_item_id not in menus
                    or saved_ingredient.restaurant_id != restaurant_id
                    or saved_recipe.ingredient_id != saved_ingredient.id
                    or not saved_ingredient.unit.strip()
                    or saved_recipe.id in recipe_ids or pair in pairs
                ):
                    raise OrderCompletionError("recipe_data_inconsistent")
                if not saved_ingredient.is_active:
                    raise OrderCompletionError("ingredient_inactive")
                previous = ingredients.get(saved_ingredient.id)
                if previous is not None and previous != saved_ingredient:
                    raise OrderCompletionError("recipe_data_inconsistent")
                ingredients[saved_ingredient.id] = saved_ingredient
                recipe_ids.add(saved_recipe.id)
                pairs.add(pair)
                covered_menus.add(saved_recipe.menu_item_id)
                amount = units_by_menu[saved_recipe.menu_item_id] * saved_recipe.quantity_required
                total = totals.get(saved_ingredient.id, Decimal("0")) + amount
                # All terms are positive. Reject overflow early; never split
                # movements or inherit the unbounded preview aggregate contract.
                if total >= Decimal("100000000"):
                    raise OrderCompletionError("requirement_out_of_range")
                totals[saved_ingredient.id] = total
            if covered_menus != menus:
                raise OrderCompletionError("recipe_incomplete")

            return tuple(
                OrderIngredientRequirement(
                    ingredient_id=ingredient_id, unit=ingredients[ingredient_id].unit,
                    quantity_required=totals[ingredient_id].quantize(Decimal("0.0001")),
                )
                for ingredient_id in sorted(totals)
            )
    except (ValidationError, ValueError, TypeError, OverflowError, DecimalException):
        raise OrderCompletionError("invalid_completion_data") from None
