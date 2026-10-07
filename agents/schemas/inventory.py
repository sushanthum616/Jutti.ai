from decimal import Decimal
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

# Backend contracts: docs/ingredient-api-contract.md and docs/inventory-api-contract.md.
# Mirrored strictly (extra="forbid") so a changed backend response fails loudly
# instead of feeding the model guessed data.

PositiveId = Annotated[int, Field(gt=0, le=2147483647)]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4)]


class Ingredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: PositiveId
    restaurant_id: PositiveId
    name: Annotated[str, Field(max_length=150)]
    unit: Annotated[str, Field(max_length=50)]
    unit_cost: Quantity
    is_active: bool


class InventoryBalance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: PositiveId
    restaurant_id: PositiveId
    ingredient_id: PositiveId
    quantity_on_hand: Quantity
    updated_at: AwareDatetime


class StockItem(BaseModel):
    """One saved balance, joined with its ingredient's name and unit."""

    model_config = ConfigDict(extra="forbid")

    ingredient: str
    unit: str
    quantity_on_hand: Quantity
    updated_at: AwareDatetime
    active: bool


class StockLevels(BaseModel):
    """What get_stock_levels returns to the model."""

    model_config = ConfigDict(extra="forbid")

    restaurant_id: PositiveId
    ingredient_filter: str | None
    items: list[StockItem]
    # Ingredients with no saved balance. A missing balance is not zero stock.
    without_balance: list[str]
    note: str | None = None
    # Every fact above in one plain sentence. Small models tend to copy the shape
    # of what they're given; a ready-made sentence keeps answers out of JSON.
    summary: str | None = None
