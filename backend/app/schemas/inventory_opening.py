"""Internal opening input, not an HTTP endpoint or an authorization mechanism."""

from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StrictStr,
    field_validator,
)

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_shortage import SavedQuantity


_DECIMAL_TEXT = re.compile(r"(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,4})?", re.ASCII)


def parse_reviewed_quantity(value: object) -> Decimal:
    """Accept Python Decimal or plain decimal text; never coerce a binary float."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str) and _DECIMAL_TEXT.fullmatch(value):
        return Decimal(value)
    raise ValueError("Use Decimal or a nonnegative decimal string with at most four places")


ReviewedQuantity = Annotated[SavedQuantity, BeforeValidator(parse_reviewed_quantity)]


class InventoryOpeningRequest(BaseModel):
    """Review preconditions for one existing ingredient balance.

    This quantity is an expected saved value, never a replacement balance.
    Restaurant and actor come separately from trusted internal execution context.
    Consumers must revalidate the request and compare it with locked database
    records before writing. Construction alone grants no permission.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    ingredient_id: IngredientIdentifier
    idempotency_key: UUID
    expected_quantity_on_hand: ReviewedQuantity
    expected_unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
    expected_updated_at: AwareDatetime
    reason: Annotated[StrictStr, Field(min_length=1, max_length=500)]

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def require_explicit_uuid(cls, value: object) -> UUID:
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            try:
                parsed = UUID(value)
            except ValueError:
                pass
            else:
                if str(parsed) == value.lower():
                    return parsed
        raise ValueError("Use a UUID object or a hyphenated UUID string")

    @field_validator("expected_unit", "reason")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text must not be blank")
        # Units and audit reasons are preserved, not silently trimmed.
        return value

    @field_validator("expected_updated_at", mode="before")
    @classmethod
    def require_explicit_timestamp(cls, value: object) -> object:
        if not isinstance(value, (datetime, str)):
            raise ValueError("Use a timezone-aware datetime or ISO timestamp")
        if isinstance(value, str) and "T" not in value and "t" not in value:
            raise ValueError("Use a timezone-aware ISO timestamp")
        return value

    @field_validator("expected_updated_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)
