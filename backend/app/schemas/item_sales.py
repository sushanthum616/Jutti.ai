"""Sales per menu item for the development-data demo (legacy development app only)."""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_serializer,
    model_validator,
)

from app.schemas.dashboard_summary import DashboardSummaryQuery
from app.schemas.restaurant import RestaurantCurrency, RestaurantTimezone

MAX_ITEM_LIMIT = 500


def _money(value: Decimal) -> str:
    # Same representation as the dashboard summary: exact, two fractional digits.
    return format(value if value != 0 else Decimal("0"), ".2f")


class ItemSalesQuery(DashboardSummaryQuery):
    """The summary's date rules plus how many items to return (best sellers first)."""

    limit: Annotated[int, Field(ge=1, le=MAX_ITEM_LIMIT)] = 10


class ItemSales(BaseModel):
    """One saved menu item's completed sales in the range."""

    model_config = ConfigDict(extra="forbid")

    menu_item_id: Annotated[StrictInt, Field(gt=0, le=2147483647)]
    name: Annotated[StrictStr, Field(max_length=150)]
    units_sold: Annotated[StrictInt, Field(gt=0)]
    order_count: Annotated[StrictInt, Field(gt=0)]
    sales_revenue: Decimal = Field(strict=True, ge=0, allow_inf_nan=False)

    @field_serializer("sales_revenue", when_used="json")
    def serialize_sales_revenue(self, value: Decimal) -> str:
        return _money(value)


class ItemSalesRead(ItemSalesQuery):
    """Top items plus totals for the whole range (not just the returned items)."""

    restaurant_id: Annotated[StrictInt, Field(gt=0, le=2147483647)]
    currency: RestaurantCurrency
    timezone: RestaurantTimezone
    completed_order_count: Annotated[StrictInt, Field(ge=0)]
    sales_revenue: Decimal = Field(strict=True, ge=0, allow_inf_nan=False)
    items_sold: Annotated[StrictInt, Field(ge=0)]
    items: list[ItemSales]

    @field_serializer("sales_revenue", when_used="json")
    def serialize_sales_revenue(self, value: Decimal) -> str:
        return _money(value)

    @model_validator(mode="after")
    def require_bounded_sorted_items(self) -> Self:
        if len(self.items) > self.limit or len(self.items) > self.items_sold:
            raise ValueError("items exceed the limit or the number of items sold")
        keys = [(-i.units_sold, -i.sales_revenue, i.menu_item_id) for i in self.items]
        if keys != sorted(keys):
            raise ValueError("items must be sorted by units, then revenue, then id")
        return self
