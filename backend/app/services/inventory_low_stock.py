"""Database-free comparison of loaded saved stock and explicit thresholds."""
from collections.abc import Iterable, Mapping
from decimal import DecimalException
from typing import TypeVar
from pydantic import BaseModel, TypeAdapter, ValidationError
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory import InventoryRead
from app.schemas.inventory_low_stock import (
    InventoryLowStockBalance, InventoryLowStockIngredient, InventoryLowStockItem,
    InventoryLowStockRead, InventoryLowStockThreshold,
)


class InventoryLowStockConsistencyError(Exception):
    """Supplied records cannot produce a consistent comparison."""
    code = "low_stock_state_inconsistent"

    def __init__(self) -> None:
        super().__init__(self.code)


Projection = TypeVar("Projection", bound=BaseModel)


def _loaded_projection(row: object, projection: type[Projection]) -> Projection:
    # Attribute-based validation could trigger lazy ORM reads or discard extras.
    if isinstance(row, Mapping):
        data = dict(row)
    elif type(row) is projection or (projection is InventoryLowStockBalance and type(row) is InventoryRead):
        # Raw declared fields revalidate bypassed construction/copies and avoid
        # serializers converting Decimal into strings, even in Python mode.
        data = dict(vars(row))
        if row.__pydantic_extra__:
            data.update(row.__pydantic_extra__)
    else:
        raise ValueError("A loaded mapping or known projection is required")
    return projection.model_validate(data)


def calculate_inventory_low_stock(
    restaurant_id: int,
    ingredient_rows: Iterable[Mapping | InventoryLowStockIngredient],
    inventory_rows: Iterable[Mapping | InventoryLowStockBalance | InventoryRead],
    threshold_rows: Iterable[Mapping | InventoryLowStockThreshold],
) -> InventoryLowStockRead:
    """Compare without reads or writes; no missing quantity or time is fabricated.

    Callers establish restaurant existence, complete selected ingredients/children
    and one coherent source snapshot. This calculator cannot prove those facts.
    Inputs must be loaded mappings or known DTOs, never ORM records. Validate all
    rows before classifying, including inactive rows and unexpected child rows.
    """
    try:
        restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
        ingredients: dict[int, InventoryLowStockIngredient] = {}
        for row in ingredient_rows:
            ingredient = _loaded_projection(row, InventoryLowStockIngredient)
            if ingredient.restaurant_id != restaurant_id or ingredient.id in ingredients:
                raise ValueError("Inconsistent ingredient identity")
            ingredients[ingredient.id] = ingredient
        balances: dict[int, InventoryLowStockBalance] = {}
        balance_ids: set[int] = set()
        for row in inventory_rows:
            balance = _loaded_projection(row, InventoryLowStockBalance)
            if (balance.restaurant_id != restaurant_id or balance.ingredient_id not in ingredients
                    or balance.ingredient_id in balances or balance.id in balance_ids):
                raise ValueError("Inconsistent balance identity")
            balances[balance.ingredient_id] = balance
            balance_ids.add(balance.id)
        thresholds: dict[int, InventoryLowStockThreshold] = {}
        for row in threshold_rows:
            threshold = _loaded_projection(row, InventoryLowStockThreshold)
            if (threshold.restaurant_id != restaurant_id or threshold.ingredient_id not in ingredients
                    or threshold.ingredient_id in thresholds
                    or threshold.unit != ingredients[threshold.ingredient_id].unit):
                raise ValueError("Inconsistent threshold identity or unit")
            thresholds[threshold.ingredient_id] = threshold
        results = []
        for ingredient_id in sorted(ingredients):
            ingredient = ingredients[ingredient_id]
            balance = balances.get(ingredient_id)
            threshold = thresholds.get(ingredient_id)
            if not ingredient.is_active:
                status = "inactive"
            elif balance is None:
                status = "unknown_stock"
            elif threshold is None:
                status = "unconfigured"
            else:
                status = "low_stock" if balance.quantity_on_hand <= threshold.threshold_quantity else "above_threshold"
            results.append(InventoryLowStockItem(
                ingredient_id=ingredient_id, name=ingredient.name, unit=ingredient.unit,
                is_active=ingredient.is_active,
                quantity_on_hand=balance.quantity_on_hand if balance else None,
                stock_updated_at=balance.updated_at if balance else None,
                threshold_quantity=threshold.threshold_quantity if threshold else None,
                threshold_unit=threshold.unit if threshold else None, status=status,
            ))
        return InventoryLowStockRead(
            restaurant_id=restaurant_id, calculation_basis="saved_stock_and_configured_thresholds",
            ingredients=tuple(results),
        )
    except (ValidationError, ValueError, TypeError, AttributeError, OverflowError, DecimalException):
        raise InventoryLowStockConsistencyError() from None
