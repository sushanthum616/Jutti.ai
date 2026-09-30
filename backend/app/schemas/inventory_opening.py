"""Internal opening input, not an HTTP endpoint or an authorization mechanism."""

from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StrictStr,
    field_validator, model_validator,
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


MAX_OPENING_BATCH_ITEMS = 100


class InventoryOpeningBatchRequest(BaseModel):
    """Bounded reviewed inputs, not permission to activate stock.

    Per-item keys retain the existing single-opening retry identity. The future
    batch service must revalidate this object, lock deterministically and use one
    transaction; looping over the committing single-item service is not atomic.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[InventoryOpeningRequest, ...] = Field(
        min_length=1, max_length=MAX_OPENING_BATCH_ITEMS,
    )

    @field_validator("items", mode="before")
    @classmethod
    def revalidate_reviewed_items(cls, value: object) -> object:
        if not isinstance(value, (list, tuple)):
            raise ValueError("Opening items must be a list or tuple")
        if not 1 <= len(value) <= MAX_OPENING_BATCH_ITEMS:
            raise ValueError("An opening batch requires between 1 and 100 items")
        # Existing nested model instances may have bypassed validation via
        # model_construct/model_copy. Feed raw fields back through the validators.
        return tuple(
            {
                name: getattr(item, name)
                for name in InventoryOpeningRequest.model_fields if hasattr(item, name)
            } if isinstance(item, InventoryOpeningRequest) else item
            for item in value
        )

    @model_validator(mode="after")
    def require_unique_ingredients_and_keys(self) -> Self:
        ingredient_ids = [item.ingredient_id for item in self.items]
        keys = [item.idempotency_key for item in self.items]
        if len(set(ingredient_ids)) != len(ingredient_ids):
            raise ValueError("Each ingredient must appear only once")
        if len(set(keys)) != len(keys):
            raise ValueError("Each opening item must use a distinct idempotency key")
        return self
