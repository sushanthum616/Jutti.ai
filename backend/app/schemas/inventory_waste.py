"""Internal waste inputs; no stock mutation or public endpoint."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_opening import ReviewedQuantity


class InventoryWasteRequest(BaseModel):
    """A positive amount to remove in one ingredient's canonical unit.

    Restaurant and actor are separate trusted execution context. Validation
    does not establish stock readiness, ownership, authorization or sufficient
    stock. The transaction service must revalidate inputs before writing.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    ingredient_id: IngredientIdentifier
    idempotency_key: UUID
    quantity: Annotated[ReviewedQuantity, Field(gt=0)]
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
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

    @field_validator("unit", "reason")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text must not be blank")
        # Preserve the exact canonical unit and audit reason; never convert units.
        return value
