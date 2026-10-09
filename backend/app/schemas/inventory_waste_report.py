"""Immutable recorded-waste report representations; arithmetic belongs to services."""

from typing import Annotated, Literal, Self
from pydantic import ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator
from app.schemas.dashboard_summary import DashboardSummaryQuery
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_movement_history import HistoryTimestamp, HistoryUnit, InventoryMovementHistorySummary
from app.schemas.inventory_shortage import Quantity
from app.schemas.restaurant import RestaurantTimezone


class InventoryWasteReportQuery(DashboardSummaryQuery):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class InventoryWasteReportRead(InventoryWasteReportQuery):
    restaurant_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: HistoryUnit
    is_active: StrictBool
    timezone: RestaurantTimezone
    calculation_basis: Literal["recorded_gross_waste_before_corrections"]
    gross_recorded_waste_quantity: Quantity | None
    qualifying_waste_operation_count: Annotated[StrictInt, Field(ge=0)]
    reversed_qualifying_waste_count: Annotated[StrictInt, Field(ge=0)]
    coverage: Literal["ledger_unavailable", "recorded_entries_only"]
    opening_recorded_at: HistoryTimestamp | None
    reconciliation: InventoryMovementHistorySummary

    @model_validator(mode="after")
    def require_consistent_coverage(self) -> Self:
        initialized = self.reconciliation.status in {"reconciled", "discrepancy"}
        if initialized != (self.coverage == "recorded_entries_only"):
            raise ValueError("Coverage must match ledger initialization")
        if initialized != (self.gross_recorded_waste_quantity is not None):
            raise ValueError("Gross quantity requires an initialized ledger")
        if initialized != (self.opening_recorded_at is not None):
            raise ValueError("Opening timestamp requires an initialized ledger")
        count = self.qualifying_waste_operation_count
        if self.reversed_qualifying_waste_count > count:
            raise ValueError("Reversed count cannot exceed qualifying count")
        if count + self.reversed_qualifying_waste_count > max(0, self.reconciliation.movement_count - 1):
            raise ValueError("Original and reversal counts cannot exceed non-opening history")
        if not initialized and count:
            raise ValueError("Unavailable ledger requires zero counts")
        if initialized and ((self.gross_recorded_waste_quantity == 0) != (count == 0)):
            raise ValueError("Zero gross requires zero qualifying count")
        return self
