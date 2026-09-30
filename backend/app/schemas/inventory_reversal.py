"""Internal non-order reversal input; no stock mutation or public endpoint."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.schemas.ingredient import IngredientIdentifier


class InventoryReversalRequest(BaseModel):
    """Identify a complete saved operation for reviewed reversal.

    Restaurant and actor are separate trusted execution context. This schema
    does not prove eligibility, original-operation kind, physical stock or that
    a reversal has not already occurred. The service must revalidate and read
    original movements rather than accept caller-supplied stock deltas.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    original_operation_id: IngredientIdentifier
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
