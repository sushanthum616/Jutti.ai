"""Read-only Expense response contract; no database access occurs here."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_serializer,
    field_validator,
)


ExpenseIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class ExpenseRead(BaseModel):
    """Saved operating expense in the restaurant's currency, with a UTC timestamp."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: ExpenseIdentifier
    restaurant_id: ExpenseIdentifier
    # Preserve stored text without imposing a new category vocabulary.
    category: Annotated[StrictStr, Field(max_length=100)]
    amount: Decimal = Field(
        strict=True,
        gt=0,
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
        description="Positive expense amount in the restaurant's currency; JSON uses a decimal string with two decimal places.",
    )
    incurred_on: Annotated[date, Field(strict=True)]
    description: Annotated[StrictStr, Field(max_length=500)]
    recorded_by_user_id: ExpenseIdentifier | None
    created_at: AwareDatetime

    @field_serializer("amount", when_used="json")
    def serialize_amount(self, value: Decimal) -> str:
        # Validation rejects excess precision; serialization never rounds money.
        return format(value, ".2f")

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)
