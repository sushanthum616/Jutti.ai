"""Read saved records only: no lifecycle changes, inventory deductions or sales inference."""

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.repositories.saved_orders import get_saved_order_rows
from app.schemas.order import OrderIdentifier
from app.schemas.saved_orders import SavedOrderRead, SavedOrdersRead


class SavedOrdersInconsistent(Exception):
    """The selected rows cannot safely form the admitted restaurant's page."""


class _StoredOrder(SavedOrderRead):
    restaurant_id: OrderIdentifier


class _PageInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    restaurant_id: OrderIdentifier
    limit: int
    before_order_id: OrderIdentifier | None


def get_saved_orders_page(session: Session, restaurant_id: int, *, limit: int = 50,
                          before_order_id: int | None = None) -> SavedOrdersRead:
    # Internal callers must also respect work bounds before reaching the query.
    arguments = _PageInput(restaurant_id=restaurant_id, limit=limit,
                           before_order_id=before_order_id)
    if not 1 <= arguments.limit <= 100:
        raise ValueError("Saved order limit is outside the supported range")
    rows = get_saved_order_rows(session, restaurant_id, limit=limit,
                                before_order_id=before_order_id)
    if len(rows) > limit + 1:
        raise SavedOrdersInconsistent()
    stored = [_StoredOrder.model_validate(row) for row in rows]
    identifiers = [row.id for row in stored]
    if (any(row.restaurant_id != restaurant_id for row in stored)
            or identifiers != sorted(set(identifiers), reverse=True)
            or (before_order_id is not None and any(i >= before_order_id for i in identifiers))):
        raise SavedOrdersInconsistent()
    # Validate the lookahead too; never silently drop a corrupt or foreign row.
    orders = tuple(SavedOrderRead(**row.model_dump(exclude={"restaurant_id"}))
                   for row in stored[:limit])
    return SavedOrdersRead(
        restaurant_id=restaurant_id, orders=orders, limit=limit,
        next_before_order_id=orders[-1].id if len(stored) > limit else None,
    )
