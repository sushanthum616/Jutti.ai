"""Read-only Inventory response contract; no database access is performed here."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_serializer,
    field_validator,
)


InventoryIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class InventoryRead(BaseModel):
    """A saved balance in the ingredient's canonical unit, with a UTC timestamp."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: InventoryIdentifier
    restaurant_id: InventoryIdentifier
    ingredient_id: InventoryIdentifier
    quantity_on_hand: Decimal = Field(
        strict=True,
        ge=0,
        max_digits=12,
        decimal_places=4,
        allow_inf_nan=False,
        description="Quantity in the ingredient's canonical unit; JSON uses a decimal string with four decimal places.",
    )
    updated_at: AwareDatetime

    @field_serializer("quantity_on_hand", when_used="json")
    def serialize_quantity(self, value: Decimal) -> str:
        # Validation rejects excess precision; serialization never rounds stock.
        return format(value if value != 0 else Decimal("0"), ".4f")

    @field_validator("updated_at")
    @classmethod
    def normalize_updated_at(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)
