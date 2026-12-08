"""Bounded primitive types for pure operational contracts."""
from datetime import datetime, timezone
from typing import Annotated
from pydantic import AfterValidator, BeforeValidator, AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, StrictStr


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always", hide_input_in_errors=True)


class ContractViolation(ValueError):
    """A safe machine code, never a provider body or validation dump."""
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


RestaurantId = Annotated[StrictInt, Field(gt=0, le=2147483647)]
ResourceId = RestaurantId


def nonblank(value: str) -> str:
    if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Nonblank text without control characters is required")
    return value


Label = Annotated[StrictStr, Field(min_length=1, max_length=150), AfterValidator(nonblank)]
OpaqueId = Annotated[StrictStr, Field(min_length=1, max_length=192, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]


def utc(value: datetime) -> datetime:
    try:
        return value.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        raise ValueError("Timestamp is outside the supported UTC range") from None


def explicit_time(value):
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("An aware timestamp is required")
        return value
    if type(value) is str and ("T" in value or "t" in value):
        return value
    raise ValueError("Use an aware datetime or an explicit ISO timestamp")


UtcTime = Annotated[AwareDatetime, BeforeValidator(explicit_time), AfterValidator(utc)]
