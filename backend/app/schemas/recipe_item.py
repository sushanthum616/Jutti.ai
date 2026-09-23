"""RecipeItem response fields; ownership validation belongs to the read service."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_serializer


RecipeItemIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class RecipeItemRead(BaseModel):
    """Saved ingredient quantity required for one unit of a menu item."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: RecipeItemIdentifier
    restaurant_id: RecipeItemIdentifier
    menu_item_id: RecipeItemIdentifier
    ingredient_id: RecipeItemIdentifier
    quantity_required: Decimal = Field(
        strict=True,
        gt=0,
        max_digits=12,
        decimal_places=4,
        allow_inf_nan=False,
        description="Positive quantity per menu-item unit, in the ingredient's canonical unit; JSON uses a decimal string with four decimal places.",
    )

    @field_serializer("quantity_required", when_used="json")
    def serialize_quantity_required(self, value: Decimal) -> str:
        # Validation rejects zero and excess precision; serialization never rounds.
        return format(value, ".4f")
