"""Internal cancellation representations; no lifecycle mutation or endpoint."""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.schemas.ingredient import IngredientIdentifier


class _CancellationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class OrderCancellationRequest(_CancellationModel):
    """Cancellation input with actor and restaurant supplied by trusted context.

    Validation proves representation only, not authorization, persisted
    cancellation or a successful idempotent retry.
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


class OrderCancellationResult(_CancellationModel):
    """Cancellation evidence representation for a future internal service.

    Validation cannot prove authorization, persisted cancellation or idempotency.
    A service must construct this from committed cancellation evidence.
    """

    cancellation_id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    order_id: IngredientIdentifier
    cancelled_by_user_id: IngredientIdentifier
    cancellation_reason: Annotated[StrictStr, Field(min_length=1, max_length=500)]
    cancelled_at: AwareDatetime
    status: Literal["cancelled"]

    @field_validator("cancellation_reason")
    @classmethod
    def require_nonblank_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Reason must not be blank")
        return value

    @field_validator("cancelled_at", mode="before")
    @classmethod
    def require_explicit_timestamp(cls, value: object) -> object:
        if not isinstance(value, (datetime, str)):
            raise ValueError("Use a timezone-aware datetime or ISO timestamp")
        if isinstance(value, str) and "T" not in value and "t" not in value:
            raise ValueError("Use a timezone-aware ISO timestamp")
        return value

    @field_validator("cancelled_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)
