"""Boundaries for a non-persistent planned-demand shortage preview.

These models validate representations and completeness, not recipe expansion
or shortage arithmetic. No endpoint, database read or stock update occurs here.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field,
    PlainSerializer, StrictInt, StrictStr, field_validator, model_validator,
)

from app.schemas.ingredient import IngredientIdentifier


MAX_PLANNED_MENU_ITEMS = 100


def require_four_places(value: Decimal) -> Decimal:
    # Do not normalize/quantize using ambient precision: aggregates may be large.
    _, digits, exponent = value.as_tuple()
    excess_places = -int(exponent) - 4
    if excess_places > 0 and any(digits[-excess_places:]):
        raise ValueError("Quantity must have at most four decimal places")
    return value


def serialize_quantity(value: Decimal) -> str:
    return format(value if value != 0 else Decimal("0"), ".4f")


Quantity = Annotated[
    Decimal,
    Field(strict=True, ge=0, allow_inf_nan=False),
    AfterValidator(require_four_places),
    PlainSerializer(serialize_quantity, return_type=str, when_used="json"),
]
RequiredQuantity = Annotated[Quantity, Field(gt=0)]
SavedQuantity = Annotated[Quantity, Field(lt=Decimal("100000000"))]


class PlannedMenuItem(BaseModel):
    """Explicit whole menu-item units; not a fractional ML forecast."""

    model_config = ConfigDict(extra="forbid")

    menu_item_id: IngredientIdentifier
    quantity: Annotated[StrictInt, Field(gt=0, le=2147483647)]


class InventoryShortageRequest(BaseModel):
    """A bounded nonempty plan; repeated menu IDs must be corrected by the caller."""

    model_config = ConfigDict(extra="forbid")

    items: list[PlannedMenuItem] = Field(min_length=1, max_length=MAX_PLANNED_MENU_ITEMS)

    @model_validator(mode="after")
    def require_unique_menu_items(self) -> Self:
        ids = [item.menu_item_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Each menu item must appear only once")
        return self


class InventoryShortageItem(BaseModel):
    """Ingredient requirement compared with a recorded balance, if available."""

    model_config = ConfigDict(extra="forbid")

    ingredient_id: IngredientIdentifier
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
    required_quantity: RequiredQuantity
    quantity_on_hand: SavedQuantity | None
    shortage_quantity: Quantity | None
    stock_updated_at: AwareDatetime | None
    status: Literal["sufficient", "shortage", "unknown_stock"]

    @field_validator("unit")
    @classmethod
    def require_nonblank_unit(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("An ingredient unit is required")
        return value

    @field_validator("stock_updated_at")
    @classmethod
    def normalize_stock_timestamp(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def require_consistent_stock_state(self) -> Self:
        if self.status == "unknown_stock":
            if any(value is not None for value in (
                self.quantity_on_hand, self.shortage_quantity, self.stock_updated_at,
            )):
                raise ValueError("Unknown stock requires null balance, shortage and timestamp")
            return self
        if any(value is None for value in (
            self.quantity_on_hand, self.shortage_quantity, self.stock_updated_at,
        )):
            raise ValueError("Recorded stock requires balance, shortage and timestamp")
        if self.status == "sufficient":
            if self.quantity_on_hand < self.required_quantity or self.shortage_quantity != 0:
                raise ValueError("Sufficient stock requires enough balance and zero shortage")
        elif self.quantity_on_hand >= self.required_quantity or self.shortage_quantity <= 0:
            raise ValueError("A shortage requires insufficient balance and a positive shortage")
        if self.shortage_quantity > self.required_quantity:
            raise ValueError("Shortage cannot exceed the required quantity")
        # The service will compute the exact difference once. Do not duplicate
        # that business formula here or invent stock for an unknown balance.
        return self


class InventoryShortageRead(InventoryShortageRequest):
    """Echo the plan and explain each ingredient's current-recipe stock comparison."""

    restaurant_id: IngredientIdentifier
    calculation_basis: Literal["current_recipes_and_saved_stock"]
    ingredients: list[InventoryShortageItem] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_ingredients(self) -> Self:
        ids = [item.ingredient_id for item in self.ingredients]
        if len(ids) != len(set(ids)):
            raise ValueError("Each ingredient must appear only once")
        return self
