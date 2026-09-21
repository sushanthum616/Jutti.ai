"""Request and response contracts for the first Restaurant API slice."""

from datetime import datetime, timezone as datetime_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    field_validator,
)


class RestaurantCreate(BaseModel):
    """Client-supplied fields; identifiers and timestamps belong to the server."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: StrictStr = Field(min_length=1, max_length=150)
    currency: StrictStr = Field(
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
        description="Three uppercase ASCII letters; format validation only.",
    )
    timezone: StrictStr = Field(
        min_length=1,
        max_length=64,
        description="Timezone recognized by the runtime timezone database, e.g. UTC.",
    )

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Use a recognized timezone such as America/Los_Angeles") from None
        return value


class RestaurantRead(RestaurantCreate):
    """A saved Restaurant, including its generated identifier and UTC timestamp."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: AwareDatetime

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        return value.astimezone(datetime_timezone.utc)
