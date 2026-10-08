"""Read-only scoped ingredient ledger history and saved-balance reconciliation."""

import logging
from decimal import DecimalException
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas.inventory_movement_history import InventoryMovementHistoryRead
from app.services.inventory_movement_history import (
    InventoryMovementHistoryError, get_inventory_movement_history,
)
from app.services.inventory_reconciliation import InventoryReconciliationError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])


def validate_history_query_parameters(request: Request) -> None:
    errors = []
    for name in request.query_params:
        values = request.query_params.getlist(name)
        if name not in {"limit", "before_movement_id"} or len(values) != 1:
            errors.append({
                "type": "extra_forbidden", "loc": ("query", name),
                "msg": "Only one limit and one before_movement_id are supported.",
                "input": values,
            })
    if errors:
        raise RequestValidationError(errors)


@router.get(
    "/{restaurant_id}/ingredients/{ingredient_id}/inventory/history",
    response_model=InventoryMovementHistoryRead,
    dependencies=[Depends(validate_history_query_parameters)],
    summary="Read ingredient movements and reconcile the saved balance",
    description=(
        "Read-only full-history reconciliation with a bounded movement page. "
        "Each request uses one snapshot; pages are not a frozen export. Movement "
        "IDs and recorded timestamps do not certify physical-event chronology. "
        "This trusted local read does not authorize public writes or repair stock."
    ),
    responses={
        404: {"description": "Ingredient not found in restaurant scope"},
        500: {"description": "Unable to read inventory movement history"},
    },
)
def read_inventory_movement_history(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    ingredient_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before_movement_id: Annotated[int | None, Query(gt=0, le=2147483647)] = None,
) -> InventoryMovementHistoryRead:
    try:
        return get_inventory_movement_history(
            session, restaurant_id, ingredient_id,
            limit=limit, before_movement_id=before_movement_id,
        )
    except (
        InventoryMovementHistoryError, InventoryReconciliationError,
        SQLAlchemyError, ValidationError, DecimalException,
    ) as exc:
        if isinstance(exc, (InventoryMovementHistoryError, InventoryReconciliationError)) and exc.code == "ingredient_not_found":
            raise HTTPException(status_code=404, detail="Ingredient not found.") from None
        logger.error("Inventory movement history read failed (%s)", type(exc).__name__, exc_info=False)
        raise HTTPException(status_code=500, detail="Unable to read inventory movement history.") from None
