"""Record a stock receipt (delivery) for the development-data demo.

Included only by create_legacy_development_app(); the supported authenticated
app does not expose it and nothing falls back to it from signed-in mode.
The development app has no sign-in, so the receipt is recorded by the
restaurant's active owner/manager with the lowest id. The signed-in app will
need real authorization before any write route like this one.

Wraps the existing record_inventory_receipt service, which owns validation,
locking, idempotent retries and ledger reconciliation.
"""

import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.models import Restaurant, User
from app.schemas.inventory_opening import ReviewedQuantity
from app.schemas.inventory_receipt import InventoryReceiptRequest
from app.schemas.inventory_shortage import Quantity
from app.services.inventory_receipt import (
    InventoryReceiptError,
    record_inventory_receipt,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["demo inventory"])

# Service rejections a client can act on; anything else is a server fault.
CONFLICT_CODES = frozenset({
    "stock_not_initialized", "unknown_stock", "unit_mismatch", "idempotency_conflict",
    "reconciliation_failed", "balance_out_of_range", "actor_not_eligible",
    "stock_ownership_inconsistent", "receipt_history_inconsistent",
})


class DemoInventoryReceiptBody(BaseModel):
    """The receipt request without ingredient_id, which comes from the path."""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: StrictStr  # checked as a hyphenated UUID by the service schema
    quantity: ReviewedQuantity
    unit: Annotated[StrictStr, Field(min_length=1, max_length=50)]
    reason: Annotated[StrictStr, Field(min_length=1, max_length=500)]


class DemoInventoryReceiptRead(BaseModel):
    """The recorded receipt, not the ingredient's current balance."""

    restaurant_id: int
    ingredient_id: int
    operation_id: int
    movement_id: int
    quantity_received: Quantity
    unit: str
    created_at: datetime
    replayed: bool  # true: an earlier receipt with this key, nothing added now


def _actor_id(session: Session, restaurant_id: int) -> int:
    actor = session.scalar(
        select(User.id)
        .where(User.restaurant_id == restaurant_id, User.is_active.is_(True),
               User.role.in_(("owner", "manager")))
        .order_by(User.id).limit(1)
    )
    if actor is not None:
        return actor
    if session.get(Restaurant, restaurant_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingredient not found.")
    raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                        detail={"code": "actor_not_eligible"})


@router.post(
    "/{restaurant_id}/ingredients/{ingredient_id}/inventory/receipts",
    status_code=status.HTTP_201_CREATED,
    response_model=DemoInventoryReceiptRead,
    summary="Record a stock receipt (development-data demo)",
    description=(
        "Adds a positive quantity in the ingredient's own unit. A retry with the "
        "same idempotency_key and body returns the original receipt with replayed=true "
        "and adds nothing. "
        "No sign-in: development app only."
    ),
    responses={
        404: {"description": "Ingredient not found in restaurant scope"},
        409: {"description": "Receipt refused; detail.code says why"},
        500: {"description": "Unable to record the receipt"},
    },
)
def create_demo_inventory_receipt(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    ingredient_id: Annotated[int, Path(gt=0, le=2147483647)],
    body: DemoInventoryReceiptBody,
    session: Annotated[Session, Depends(get_db)],
) -> DemoInventoryReceiptRead:
    try:
        request = InventoryReceiptRequest(ingredient_id=ingredient_id, **body.model_dump())
    except ValidationError as exc:
        raise RequestValidationError([
            {**error, "loc": ("body", *error["loc"])}
            for error in exc.errors(include_url=False, include_context=False)
        ]) from None
    try:
        actor_id = _actor_id(session, restaurant_id)
        # The service needs a fresh session and owns its own transaction.
        session.rollback()
        result = record_inventory_receipt(session, restaurant_id, actor_id, request)
    except InventoryReceiptError as exc:
        if exc.code == "ingredient_not_found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="Ingredient not found.") from None
        if exc.code in CONFLICT_CODES:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail={"code": exc.code}) from None
        logger.error("Demo inventory receipt failed (%s)", exc.code)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Unable to record the receipt.") from None
    except SQLAlchemyError as exc:
        logger.error("Demo inventory receipt failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Unable to record the receipt.") from None
    return DemoInventoryReceiptRead(
        restaurant_id=result.restaurant_id, ingredient_id=result.ingredient_id,
        operation_id=result.operation_id, movement_id=result.movement_id,
        quantity_received=result.quantity_received, unit=result.unit,
        created_at=result.created_at, replayed=result.replayed,
    )
