from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SalesSummary(BaseModel):
    """Mirrors the backend's dashboard sales summary response
    (docs/dashboard-summary-api-contract.md)."""

    model_config = ConfigDict(extra="forbid")

    restaurant_id: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    timezone: str = Field(min_length=1)
    start_date: date
    end_date: date
    completed_order_count: int = Field(ge=0)
    # Money stays Decimal end to end; floats can't represent cents exactly.
    sales_revenue: Decimal = Field(ge=0, decimal_places=2)

    @model_validator(mode="after")
    def check_date_order(self) -> "SalesSummary":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self
