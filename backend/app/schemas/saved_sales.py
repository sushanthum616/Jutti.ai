"""Saved sales are local operational calculations, without verified POS coverage."""
from typing import Literal, Self

from pydantic import ConfigDict, model_validator

from app.schemas.dashboard_summary import DashboardSummaryQuery, DashboardSummaryRead


class SavedSalesQuery(DashboardSummaryQuery):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    @model_validator(mode="after")
    def require_bounded_period(self) -> Self:
        if (self.end_date - self.start_date).days + 1 > 31:
            raise ValueError("Saved sales supports at most 31 inclusive days")
        return self


class SavedSalesSummaryRead(DashboardSummaryRead):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    calculation_basis: Literal["saved_completed_order_items"] = "saved_completed_order_items"
    source_coverage: Literal["not_established"] = "not_established"

    @model_validator(mode="after")
    def require_bounded_period(self) -> Self:
        SavedSalesQuery(start_date=self.start_date, end_date=self.end_date)
        return self
