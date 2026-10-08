"""Exact, immutable response contracts for an ingredient's movement history."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator, AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer,
    StrictBool, StrictInt, StrictStr, ValidationInfo, model_validator,
)

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_shortage import SavedQuantity, require_four_places, serialize_quantity


def require_nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("A nonblank stored value is required")
    return value


def require_aware_datetime(value: object, info: ValidationInfo) -> object:
    # Stored Python values must already be aware datetimes. JSON may carry the
    # explicit ISO timestamp strings emitted by this response contract.
    if info.mode == "json" and isinstance(value, str) and ("T" in value or " " in value):
        return value
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An explicit timezone-aware datetime is required")
    return value


def normalize_timestamp(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


HistoryTimestamp = Annotated[
    AwareDatetime, BeforeValidator(require_aware_datetime), AfterValidator(normalize_timestamp),
]
HistoryUnit = Annotated[StrictStr, Field(min_length=1, max_length=50), AfterValidator(require_nonblank)]
HistoryReason = Annotated[StrictStr, Field(min_length=1, max_length=500), AfterValidator(require_nonblank)]
HistoryLimit = Annotated[StrictInt, Field(ge=1, le=100)]
SignedQuantity = Annotated[
    Decimal, Field(strict=True, allow_inf_nan=False),
    AfterValidator(require_four_places),
    PlainSerializer(serialize_quantity, return_type=str, when_used="json"),
]
MovementQuantity = Annotated[SignedQuantity, Field(gt=Decimal("-100000000"), lt=Decimal("100000000"))]
MovementKind = Literal["opening", "receipt", "adjustment", "waste", "order_consumption", "reversal"]


class InventoryMovementHistorySummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    status: Literal["unknown_stock", "uninitialized", "reconciled", "discrepancy"]
    quantity_on_hand: SavedQuantity | None
    stock_updated_at: HistoryTimestamp | None
    ledger_quantity: SignedQuantity | None
    difference: SignedQuantity | None
    movement_count: Annotated[StrictInt, Field(ge=0)]
    opening_operation_id: IngredientIdentifier | None

    @model_validator(mode="after")
    def require_consistent_state(self) -> Self:
        saved = self.quantity_on_hand is not None
        if saved != (self.stock_updated_at is not None):
            raise ValueError("Saved quantity and timestamp must occur together")
        initialized = self.movement_count > 0
        if any((value is not None) != initialized for value in (
            self.ledger_quantity, self.difference, self.opening_operation_id,
        )):
            raise ValueError("History quantities and opening require a nonzero count")
        if self.status == "unknown_stock":
            if saved or initialized:
                raise ValueError("Unknown stock cannot have saved stock or history")
        elif self.status == "uninitialized":
            if not saved or initialized:
                raise ValueError("Uninitialized stock requires a balance without history")
        elif not saved or not initialized:
            raise ValueError("Reconciliation requires saved stock and history")
        elif (self.difference == 0) != (self.status == "reconciled"):
            raise ValueError("Reconciled status requires zero difference")
        return self


class InventoryMovementHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    movement_id: IngredientIdentifier
    operation_id: IngredientIdentifier
    kind: MovementKind
    quantity_delta: MovementQuantity
    unit: HistoryUnit
    is_opening: StrictBool
    operation_recorded_at: HistoryTimestamp
    reason: HistoryReason
    order_id: IngredientIdentifier | None
    reverses_operation_id: IngredientIdentifier | None


class InventoryMovementHistoryRead(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    restaurant_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    name: Annotated[StrictStr, Field(max_length=150)]
    unit: HistoryUnit
    is_active: StrictBool
    reconciliation: InventoryMovementHistorySummary
    movements: tuple[InventoryMovementHistoryItem, ...]
    limit: HistoryLimit
    next_before_movement_id: IngredientIdentifier | None

    @model_validator(mode="after")
    def require_consistent_page(self) -> Self:
        ids = [row.movement_id for row in self.movements]
        if ids != sorted(set(ids), reverse=True):
            raise ValueError("Movement IDs must be unique and descending")
        if len(ids) > self.limit or len(ids) > self.reconciliation.movement_count:
            raise ValueError("Page cannot exceed limit or full history count")
        if any(row.unit != self.unit for row in self.movements):
            raise ValueError("Movement units must match the current ingredient unit")
        if self.next_before_movement_id is not None and (
            len(ids) != self.limit or self.next_before_movement_id != ids[-1]
            or self.reconciliation.movement_count <= len(ids)
        ):
            raise ValueError("Next cursor requires a full page and additional history")
        return self
