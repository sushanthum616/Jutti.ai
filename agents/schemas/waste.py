"""Recorded ingredient waste report (docs/inventory-waste-report-api-contract.md).

Mirrored strictly: quantities must arrive as exact four-place decimal strings
(a JSON number or a rounded string is rejected, never coerced), and the
status-dependent null rules are checked here too, so a report that breaks the
contract fails loudly instead of being summarized for the manager.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

_UNSIGNED = re.compile(r"\d+\.\d{4}")
_SIGNED = re.compile(r"-?\d+\.\d{4}")


def _exact_text(pattern: re.Pattern) -> BeforeValidator:
    def check(value: Any) -> Any:
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise ValueError("expected a decimal string with exactly four places")
        return value

    return BeforeValidator(check)


def _require_text(value: Any) -> Any:
    # Dates and timestamps arrive as text; a number here is a broken response.
    if not isinstance(value, str):
        raise ValueError("expected text")
    return value


PositiveId = Annotated[StrictInt, Field(gt=0, le=2147483647)]
Count = Annotated[StrictInt, Field(ge=0)]
# Saved balances and gross waste are never negative; ledger sums and differences can be.
UnsignedQuantity = Annotated[Decimal, _exact_text(_UNSIGNED)]
SignedQuantity = Annotated[Decimal, _exact_text(_SIGNED)]
Timestamp = Annotated[AwareDatetime, BeforeValidator(_require_text)]
CalendarDate = Annotated[date, BeforeValidator(_require_text)]
LedgerStatus = Literal["unknown_stock", "uninitialized", "reconciled", "discrepancy"]


class Reconciliation(BaseModel):
    """The ingredient's current saved balance against its full stock ledger."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: LedgerStatus
    quantity_on_hand: UnsignedQuantity | None
    stock_updated_at: Timestamp | None
    ledger_quantity: SignedQuantity | None
    difference: SignedQuantity | None
    movement_count: Count
    opening_operation_id: PositiveId | None

    @model_validator(mode="after")
    def check_state(self) -> "Reconciliation":
        saved = self.quantity_on_hand is not None
        if saved != (self.stock_updated_at is not None):
            raise ValueError("saved quantity and timestamp must occur together")
        initialized = self.movement_count > 0
        if any((value is not None) != initialized
               for value in (self.ledger_quantity, self.difference, self.opening_operation_id)):
            raise ValueError("ledger figures require a nonzero movement count")
        if self.status == "unknown_stock" and (saved or initialized):
            raise ValueError("unknown stock cannot have a balance or ledger")
        if self.status == "uninitialized" and (not saved or initialized):
            raise ValueError("uninitialized stock has a balance and no ledger")
        if self.status in {"reconciled", "discrepancy"}:
            if not saved or not initialized:
                raise ValueError("reconciliation needs a balance and a ledger")
            if self.difference != self.quantity_on_hand - self.ledger_quantity:
                raise ValueError("difference must be saved quantity minus ledger quantity")
            if (self.difference == 0) != (self.status == "reconciled"):
                raise ValueError("only a zero difference is reconciled")
        return self


class WasteReport(BaseModel):
    """GET /restaurants/{id}/ingredients/{ingredient_id}/inventory/waste."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    restaurant_id: PositiveId
    ingredient_id: PositiveId
    name: Annotated[StrictStr, Field(min_length=1, max_length=150)]
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
    is_active: StrictBool
    start_date: CalendarDate
    end_date: CalendarDate
    timezone: Annotated[StrictStr, Field(min_length=1)]
    calculation_basis: Literal["recorded_gross_waste_before_corrections"]
    gross_recorded_waste_quantity: UnsignedQuantity | None
    qualifying_waste_operation_count: Count
    reversed_qualifying_waste_count: Count
    coverage: Literal["ledger_unavailable", "recorded_entries_only"]
    opening_recorded_at: Timestamp | None
    reconciliation: Reconciliation

    @model_validator(mode="after")
    def check_coverage(self) -> "WasteReport":
        initialized = self.reconciliation.status in {"reconciled", "discrepancy"}
        if initialized != (self.coverage == "recorded_entries_only"):
            raise ValueError("coverage must match ledger initialization")
        if initialized != (self.gross_recorded_waste_quantity is not None):
            raise ValueError("a gross figure requires an initialized ledger")
        if initialized != (self.opening_recorded_at is not None):
            raise ValueError("an opening timestamp requires an initialized ledger")
        count = self.qualifying_waste_operation_count
        if self.reversed_qualifying_waste_count > count:
            raise ValueError("reversed entries cannot exceed original entries")
        if count + self.reversed_qualifying_waste_count > max(0, self.reconciliation.movement_count - 1):
            raise ValueError("entries cannot exceed the non-opening ledger history")
        if initialized and (self.gross_recorded_waste_quantity == 0) != (count == 0):
            raise ValueError("zero gross waste means zero original entries")
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self


class IngredientWaste(WasteReport):
    """What get_ingredient_waste returns to the model: the validated report plus
    every fact in one plain sentence, which small models copy instead of JSON."""

    summary: str
