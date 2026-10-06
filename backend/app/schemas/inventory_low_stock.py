"""Strict loaded projections and immutable saved-stock comparison results."""
from datetime import datetime, timezone
from typing import Annotated, Literal, Self
from pydantic import (AfterValidator, AwareDatetime, BaseModel, BeforeValidator,
                      ConfigDict, Field, StrictBool, StrictStr, field_validator, model_validator)
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_shortage import SavedQuantity


def require_nonblank_unit(value: str) -> str:
    if not value.strip():
        raise ValueError("An ingredient unit is required")
    return value


def require_explicit_timestamp(value: object) -> object:
    if not isinstance(value, (datetime, str)):
        raise ValueError("An aware datetime or ISO timestamp is required")
    if isinstance(value, str) and not any(separator in value for separator in ("T", "t", " ")):
        raise ValueError("An ISO timestamp is required")
    return value


LowStockUnit = Annotated[StrictStr, Field(min_length=1, max_length=50), AfterValidator(require_nonblank_unit)]
LowStockTimestamp = Annotated[AwareDatetime, BeforeValidator(require_explicit_timestamp)]
LowStockStatus = Literal["inactive", "unknown_stock", "unconfigured", "low_stock", "above_threshold"]


class _LowStockModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")


class InventoryLowStockIngredient(_LowStockModel):
    """Loaded ingredient facts independent of current unit cost."""
    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: LowStockUnit
    is_active: StrictBool


class InventoryLowStockThreshold(_LowStockModel):
    """Explicit threshold; absence means no row, never a partially populated row."""
    restaurant_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    threshold_quantity: SavedQuantity
    unit: LowStockUnit


class InventoryLowStockBalance(_LowStockModel):
    """Loaded balance with an explicit aware saved timestamp."""
    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    quantity_on_hand: SavedQuantity
    updated_at: LowStockTimestamp

    @field_validator("updated_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)


class InventoryLowStockItem(_LowStockModel):
    """Independent saved facts and their comparison's priority label."""
    ingredient_id: IngredientIdentifier
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: LowStockUnit
    is_active: StrictBool
    quantity_on_hand: SavedQuantity | None
    stock_updated_at: LowStockTimestamp | None
    threshold_quantity: SavedQuantity | None
    threshold_unit: LowStockUnit | None
    status: LowStockStatus

    @field_validator("stock_updated_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def require_consistent_facts(self) -> Self:
        if (self.quantity_on_hand is None) != (self.stock_updated_at is None):
            raise ValueError("Stock and timestamp must be present together")
        if (self.threshold_quantity is None) != (self.threshold_unit is None):
            raise ValueError("Threshold and unit must be present together")
        if self.threshold_unit is not None and self.threshold_unit != self.unit:
            raise ValueError("Configured unit must match the ingredient unit")
        if not self.is_active:
            expected = "inactive"
        elif self.quantity_on_hand is None:
            expected = "unknown_stock"
        elif self.threshold_quantity is None:
            expected = "unconfigured"
        else:
            expected = "low_stock" if self.quantity_on_hand <= self.threshold_quantity else "above_threshold"
        if self.status != expected:
            raise ValueError("Status must agree with supplied facts")
        return self


class InventoryLowStockRead(_LowStockModel):
    """Comparison only; no claim of stock freshness or ledger health."""
    restaurant_id: IngredientIdentifier
    calculation_basis: Literal["saved_stock_and_configured_thresholds"]
    ingredients: tuple[InventoryLowStockItem, ...]

    @model_validator(mode="after")
    def require_ordered_unique_ingredients(self) -> Self:
        ids = [item.ingredient_id for item in self.ingredients]
        if ids != sorted(set(ids)):
            raise ValueError("Ingredients must be unique and sorted by ID")
        return self
