"""Read-only Ingredient response contract; no database access occurs here."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, field_serializer


IngredientIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class IngredientRead(BaseModel):
    """Saved ingredient details and current cost per canonical ingredient unit."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    # Read stored values without trimming text or inventing a unit vocabulary.
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: Annotated[StrictStr, Field(max_length=50)]
    unit_cost: Decimal = Field(
        strict=True,
        ge=0,
        max_digits=12,
        decimal_places=4,
        allow_inf_nan=False,
        description="Current cost per canonical ingredient unit; JSON uses a decimal string with four decimal places.",
    )
    is_active: StrictBool

    @field_serializer("unit_cost", when_used="json")
    def serialize_unit_cost(self, value: Decimal) -> str:
        # Validation rejects excess precision; serialization never rounds costs.
        return format(value if value != 0 else Decimal("0"), ".4f")
