"""Dashboard summary boundaries; querying and sales calculations belong to services."""

from datetime import date
from decimal import Decimal
import re
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    field_serializer,
    field_validator,
    model_validator,
)

from app.schemas.restaurant import RestaurantCurrency, RestaurantTimezone


MAX_REPORT_DAYS = 366


def parse_calendar_date(value: object) -> date:
    # Pydantic's default date coercion also accepts timestamps; this contract does not.
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("Use a valid calendar date in YYYY-MM-DD format")


CalendarDate = Annotated[date, BeforeValidator(parse_calendar_date)]


class DashboardSummaryQuery(BaseModel):
    """Inclusive restaurant-local dates; duplicate HTTP keys need router validation."""

    model_config = ConfigDict(extra="forbid")

    start_date: CalendarDate
    end_date: CalendarDate

    @model_validator(mode="after")
    def validate_date_range(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days + 1 > MAX_REPORT_DAYS:
            raise ValueError("The inclusive date range must not exceed 366 days")
        return self


class DashboardSummaryRead(DashboardSummaryQuery):
    """Calculated summary values with exact monetary JSON serialization."""

    restaurant_id: Annotated[StrictInt, Field(gt=0, le=2147483647)]
    currency: RestaurantCurrency
    timezone: RestaurantTimezone
    completed_order_count: Annotated[StrictInt, Field(ge=0)]
    sales_revenue: Decimal = Field(
        strict=True,
        ge=0,
        allow_inf_nan=False,
        description="Completed-sale subtotal in the restaurant currency; JSON uses a decimal string with exactly two fractional digits.",
    )

    @field_validator("sales_revenue")
    @classmethod
    def require_exact_cents(cls, value: Decimal) -> Decimal:
        # Inspect digits instead of normalize()/quantize(): those use the ambient
        # Decimal precision and can hide sub-cent digits on large aggregates.
        _, digits, exponent = value.as_tuple()
        excess_places = -int(exponent) - 2
        if excess_places > 0 and any(digits[-excess_places:]):
            raise ValueError("sales_revenue must have at most two decimal places")
        return value

    @field_serializer("sales_revenue", when_used="json")
    def serialize_sales_revenue(self, value: Decimal) -> str:
        # Aggregates may exceed a single sale_price column; validation never rounds.
        return format(value if value != 0 else Decimal("0"), ".2f")
