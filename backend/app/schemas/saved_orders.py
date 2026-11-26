"""Bounded saved-order page; IDs describe record order, not event chronology."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from app.schemas.inventory_movement_history import HistoryTimestamp
from app.schemas.order import OrderIdentifier


class SavedOrderRead(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    id: OrderIdentifier
    status: Literal["open", "completed", "cancelled"]
    created_at: HistoryTimestamp
    completed_at: HistoryTimestamp | None


class SavedOrdersRead(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    restaurant_id: OrderIdentifier
    orders: tuple[SavedOrderRead, ...]
    limit: Annotated[StrictInt, Field(ge=1, le=100)]
    next_before_order_id: OrderIdentifier | None

    @model_validator(mode="after")
    def require_consistent_page(self) -> Self:
        identifiers = [order.id for order in self.orders]
        if identifiers != sorted(set(identifiers), reverse=True) or len(identifiers) > self.limit:
            raise ValueError("Saved order IDs must be unique, descending and within the limit")
        if self.next_before_order_id is not None and (
            len(identifiers) != self.limit or self.next_before_order_id != identifiers[-1]
        ):
            raise ValueError("A continuation cursor requires a full page ending at that ID")
        return self
