"""Read-only MenuItem response contract; no database access occurs here."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, field_serializer


MenuItemIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class MenuItemRead(BaseModel):
    """Saved menu details and current selling price in the restaurant's currency."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: MenuItemIdentifier
    restaurant_id: MenuItemIdentifier
    # Preserve stored text without trimming or inventing a category vocabulary.
    name: Annotated[StrictStr, Field(max_length=150)]
    category: Annotated[StrictStr, Field(max_length=100)]
    price: Decimal = Field(
        strict=True,
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
        description="Current selling price in the restaurant's currency; JSON uses a decimal string with two decimal places.",
    )
    is_active: StrictBool

    @field_serializer("price", when_used="json")
    def serialize_price(self, value: Decimal) -> str:
        # Validation rejects excess precision; serialization never rounds prices.
        return format(value if value != 0 else Decimal("0"), ".2f")
