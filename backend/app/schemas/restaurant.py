"""Request and response contracts for Restaurant endpoints."""

from datetime import datetime, timezone as datetime_timezone
from typing import Annotated, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema


def validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Use a recognized timezone such as America/Los_Angeles") from None
    return value


RestaurantName = Annotated[StrictStr, Field(min_length=1, max_length=150)]
RestaurantCurrency = Annotated[
    StrictStr,
    Field(
        min_length=3, max_length=3, pattern=r"^[A-Z]{3}$",
        description="Three uppercase ASCII letters; format validation only.",
    ),
]
RestaurantTimezone = Annotated[
    StrictStr,
    Field(
        min_length=1, max_length=64,
        description="Timezone recognized by the runtime timezone database, e.g. UTC.",
    ),
    AfterValidator(validate_timezone),
]


class RestaurantCreate(BaseModel):
    """Client-supplied fields; identifiers and timestamps belong to the server."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: RestaurantName
    currency: RestaurantCurrency
    timezone: RestaurantTimezone


class RestaurantUpdate(BaseModel):
    """Omit unchanged fields; supplied fields must have non-null valid values."""

    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True,
        json_schema_extra={"minProperties": 1},
    )

    # None represents omission internally, never an accepted JSON null value.
    name: RestaurantName | SkipJsonSchema[None] = None
    currency: RestaurantCurrency | SkipJsonSchema[None] = None
    timezone: RestaurantTimezone | SkipJsonSchema[None] = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Updated fields must not be null")
        return self


class RestaurantRead(RestaurantCreate):
    """A saved Restaurant, including its generated identifier and UTC timestamp."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: AwareDatetime

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        return value.astimezone(datetime_timezone.utc)
