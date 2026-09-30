"""Internal order-completion contracts; no endpoint or stock mutation."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, StrictStr,
    field_validator, model_validator,
)

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_adjustment import AdjustmentDelta


class _CompletionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class OrderCompletionRequest(_CompletionModel):
    """Complete the current locked order, with identity supplied by trusted context.

    Validation proves representation only, not actor eligibility, ownership,
    stock readiness, recipe completeness or permission to write.
    """

    order_id: IngredientIdentifier
    idempotency_key: UUID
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

    @field_validator("reason")
    @classmethod
    def require_nonblank_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Reason must not be blank")
        return value


class OrderCompletionMovement(_CompletionModel):
    """Saved consumption evidence, never a caller-supplied deduction plan."""

    movement_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    quantity_delta: AdjustmentDelta
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]

    @field_validator("quantity_delta")
    @classmethod
    def require_negative_delta(cls, value: Decimal) -> Decimal:
        if value >= 0:
            raise ValueError("Consumption delta must be negative")
        return value

    @field_validator("unit")
    @classmethod
    def require_nonblank_unit(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Unit must not be blank")
        return value


class OrderCompletionResult(_CompletionModel):
    """Original operation evidence, not a statement about current stock.

    The service must construct this from committed transaction evidence. Schema
    validation cannot prove database ownership, history integrity or completion.
    """

    restaurant_id: IngredientIdentifier
    order_id: IngredientIdentifier
    operation_id: IngredientIdentifier
    completed_at: AwareDatetime
    created_at: AwareDatetime
    movements: tuple[OrderCompletionMovement, ...] = Field(min_length=1)

    @field_validator("completed_at", "created_at", mode="before")
    @classmethod
    def require_explicit_timestamp(cls, value: object) -> object:
        if not isinstance(value, (datetime, str)):
            raise ValueError("Use a timezone-aware datetime or ISO timestamp")
        if isinstance(value, str) and "T" not in value and "t" not in value:
            raise ValueError("Use a timezone-aware ISO timestamp")
        return value

    @field_validator("completed_at", "created_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @field_validator("movements", mode="before")
    @classmethod
    def require_sequence(cls, value: object) -> object:
        if not isinstance(value, (list, tuple)):
            raise ValueError("Movements must be a list or tuple")
        return value

    @model_validator(mode="after")
    def require_unique_ordered_movements(self) -> Self:
        ingredients = [row.ingredient_id for row in self.movements]
        movement_ids = [row.movement_id for row in self.movements]
        if ingredients != sorted(set(ingredients)):
            raise ValueError("Movements must have unique ingredients in increasing ID order")
        if len(set(movement_ids)) != len(movement_ids):
            raise ValueError("Movement IDs must be unique")
        return self
