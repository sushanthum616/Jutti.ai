"""Order response contract; database reads and lifecycle rules belong elsewhere."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, field_validator


OrderIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class OrderRead(BaseModel):
    """Saved order fields with UTC timestamps; no derived totals or item details."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: OrderIdentifier
    restaurant_id: OrderIdentifier
    status: Literal["open", "completed", "cancelled"]
    created_at: AwareDatetime
    completed_at: AwareDatetime | None
    recorded_by_user_id: OrderIdentifier | None

    @field_validator("created_at", "completed_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value is not None else None
