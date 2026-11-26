from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DishSales(BaseModel):
    """One item of the backend's item-sales response (docs/demo-item-sales-contract.md)."""

    model_config = ConfigDict(extra="forbid")

    menu_item_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=150)
    units_sold: int = Field(gt=0)
    order_count: int = Field(gt=0)
    sales_revenue: Decimal = Field(ge=0, decimal_places=2)


class ItemSales(BaseModel):
    """Mirrors the backend's demo item-sales response strictly, so a changed
    backend fails loudly instead of feeding the model guessed data."""

    model_config = ConfigDict(extra="forbid")

    restaurant_id: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    timezone: str = Field(min_length=1)
    start_date: date
    end_date: date
    limit: int = Field(ge=1, le=500)
    completed_order_count: int = Field(ge=0)
    sales_revenue: Decimal = Field(ge=0, decimal_places=2)
    items_sold: int = Field(ge=0)
    items: list[DishSales]

    @model_validator(mode="after")
    def check_consistency(self) -> "ItemSales":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        if len(self.items) > min(self.limit, self.items_sold):
            raise ValueError("more items than the limit or the items sold")
        return self


class TopDish(BaseModel):
    """What the model sees for one dish."""

    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    dish: str
    units_sold: int
    orders: int
    sales_revenue: Decimal = Field(decimal_places=2)
    share_of_revenue_percent: Decimal = Field(decimal_places=1)


class TopDishes(BaseModel):
    """What get_top_dishes returns. Every number comes from the backend's response;
    shares and the summary sentence are computed in code, not by the model."""

    model_config = ConfigDict(extra="forbid")

    period: str
    start_date: date
    end_date: date
    currency: str
    completed_order_count: int
    sales_revenue: Decimal = Field(decimal_places=2)
    dishes_sold: int
    dishes: list[TopDish]
    summary: str
