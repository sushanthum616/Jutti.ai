"""Strict internal threshold command and original success contracts."""
from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StrictStr, field_serializer, field_validator
from app.schemas.ingredient import IngredientIdentifier


def parse_quantity(value):
    if isinstance(value, str):
        if not re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,4})?", value, re.ASCII):
            raise ValueError("Use plain nonnegative decimal text")
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite() or not Decimal(0) <= value < Decimal("100000000"):
        raise ValueError("Use a finite Decimal in range")
    digits = value.as_tuple().digits
    exponent = value.as_tuple().exponent
    if exponent < -4 and any(digits[max(0, len(digits) + exponent + 4):]):
        raise ValueError("Quantity must be exact at four places")
    return value


ThresholdQuantity = Annotated[Decimal, BeforeValidator(parse_quantity)]
ThresholdUnit = Annotated[StrictStr, Field(min_length=1, max_length=50)]


def canonical_quantity(value):
    return format(value if value != 0 else Decimal(0), ".4f")


class InventoryThresholdConfigurationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")
    ingredient_id: IngredientIdentifier
    idempotency_key: UUID
    threshold_quantity: ThresholdQuantity
    unit: ThresholdUnit

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def explicit_uuid(cls, value):
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            try:
                parsed = UUID(value)
                if str(parsed) == value.lower():
                    return parsed
            except ValueError:
                pass
        raise ValueError("Use a UUID object or hyphenated UUID string")

    @field_validator("unit")
    @classmethod
    def nonblank_unit(cls, value):
        if not value.strip():
            raise ValueError("Unit must not be blank")
        return value

    @field_serializer("threshold_quantity", when_used="json")
    def serialize_quantity(self, value):
        return canonical_quantity(value)


class InventoryThresholdConfigurationResult(InventoryThresholdConfigurationRequest):
    command_id: IngredientIdentifier
    event_id: IngredientIdentifier
    threshold_id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    recorded_by_user_id: IngredientIdentifier
    outcome: Literal["created", "unchanged"]
    registered_at: AwareDatetime
    configured_at: AwareDatetime

    @field_validator("registered_at", "configured_at", mode="before")
    @classmethod
    def explicit_datetime(cls, value):
        if not isinstance(value, datetime):
            raise ValueError("Stored timestamps must be aware datetimes")
        return value

    @field_validator("registered_at", "configured_at")
    @classmethod
    def utc_datetime(cls, value):
        return value.astimezone(timezone.utc)
