"""Daily sales boundaries for the development-data demo (legacy development app only)."""

import datetime as dt
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_serializer,
    model_validator,
)

from app.schemas.dashboard_summary import DashboardSummaryQuery
from app.schemas.restaurant import RestaurantCurrency, RestaurantTimezone


class DailySalesDay(BaseModel):
    """One restaurant-local day. Zero means no qualifying saved completed orders."""

    model_config = ConfigDict(extra="forbid")

    date: dt.date
    completed_order_count: Annotated[StrictInt, Field(ge=0)]
    sales_revenue: Decimal = Field(strict=True, ge=0, allow_inf_nan=False)

    @field_serializer("sales_revenue", when_used="json")
    def serialize_sales_revenue(self, value: Decimal) -> str:
        # Same representation as the dashboard summary: exact, two fractional digits.
        return format(value if value != 0 else Decimal("0"), ".2f")


class DailySalesRead(DashboardSummaryQuery):
    """Every day from start_date to end_date, in order, with the summary's semantics."""

    restaurant_id: Annotated[StrictInt, Field(gt=0, le=2147483647)]
    currency: RestaurantCurrency
    timezone: RestaurantTimezone
    days: list[DailySalesDay]

    @model_validator(mode="after")
    def require_every_day_in_order(self) -> Self:
        span = (self.end_date - self.start_date).days + 1
        expected = [self.start_date + dt.timedelta(days=i) for i in range(span)]
        if [day.date for day in self.days] != expected:
            raise ValueError("days must list every date in the range, in order")
        return self
