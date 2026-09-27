"""Ingredient-consumption contracts; no routes, queries or stock updates."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel, ConfigDict, Field, StrictStr,
    field_serializer, field_validator, model_validator,
)

from app.schemas.dashboard_summary import DashboardSummaryQuery
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.restaurant import RestaurantTimezone


class IngredientConsumptionQuery(DashboardSummaryQuery):
    """Reuse the validated inclusive local-date range, including its 366-day cap."""


class IngredientConsumptionItem(BaseModel):
    """One current-recipe estimate in the ingredient's canonical unit."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    ingredient_id: IngredientIdentifier
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
    estimated_quantity: Decimal = Field(
        strict=True,
        gt=0,
        allow_inf_nan=False,
        description=(
            "Estimated usage from completed orders and current recipes, in the "
            "ingredient's canonical unit. JSON uses an exact four-place decimal "
            "string. This is not a stock deduction or historical consumption."
        ),
    )

    @field_validator("unit")
    @classmethod
    def require_recorded_unit(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("An ingredient unit is required")
        return value

    @field_validator("estimated_quantity")
    @classmethod
    def require_exact_four_places(cls, value: Decimal) -> Decimal:
        # Inspect digits without ambient-context arithmetic. Aggregates can
        # exceed an individual Numeric(12,4) column and must never be rounded.
        _, digits, exponent = value.as_tuple()
        excess_places = -int(exponent) - 4
        if excess_places > 0 and any(digits[-excess_places:]):
            raise ValueError("estimated_quantity must have at most four decimal places")
        return value

    @field_serializer("estimated_quantity", when_used="json")
    def serialize_estimated_quantity(self, value: Decimal) -> str:
        return format(value, ".4f")


class IngredientConsumptionRead(IngredientConsumptionQuery):
    """Reporting context plus estimates; an empty ingredients list means no usage."""

    restaurant_id: IngredientIdentifier
    timezone: RestaurantTimezone
    calculation_basis: Literal["current_recipes"]
    ingredients: list[IngredientConsumptionItem]

    @model_validator(mode="after")
    def require_unique_ingredients(self) -> Self:
        identifiers = [row.ingredient_id for row in self.ingredients]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Each ingredient must appear only once")
        return self
