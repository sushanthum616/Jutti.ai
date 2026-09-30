"""Internal signed adjustment input; no balance mutation or public endpoint."""

from decimal import Decimal
import re
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field,
    PlainSerializer, StrictStr, field_validator,
)

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_shortage import require_four_places, serialize_quantity


_SIGNED_DECIMAL_TEXT = re.compile(r"-?(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,4})?", re.ASCII)


def parse_adjustment_delta(value: object) -> Decimal:
    """Accept exact Decimal or plain signed decimal text, never numeric coercion."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str) and _SIGNED_DECIMAL_TEXT.fullmatch(value):
        return Decimal(value)
    raise ValueError("Use Decimal or a plain signed decimal string with at most four places")


AdjustmentDelta = Annotated[
    Decimal,
    Field(strict=True, gt=Decimal("-100000000"), lt=Decimal("100000000"), allow_inf_nan=False),
    BeforeValidator(parse_adjustment_delta),
    AfterValidator(require_four_places),
    PlainSerializer(serialize_quantity, return_type=str, when_used="json"),
]


class InventoryAdjustmentRequest(BaseModel):
    """An explicit signed change, never a replacement balance.

    Restaurant and actor are separate trusted execution context. This validates
    representations, not ownership, authorization, stock readiness or the
    resulting balance. The transaction service must revalidate before writing.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    ingredient_id: IngredientIdentifier
    idempotency_key: UUID
    quantity_delta: AdjustmentDelta
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
    reason: Annotated[StrictStr, Field(min_length=1, max_length=500)]

    @field_validator("quantity_delta")
    @classmethod
    def require_nonzero_delta(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("Adjustment delta must not be zero")
        return value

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
        return value
