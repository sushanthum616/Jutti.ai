"""Read-only HTTP comparison of saved stock and configured thresholds."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas.inventory_low_stock import InventoryLowStockRead
from app.services.inventory_low_stock import (
    InventoryLowStockConsistencyError,
    get_inventory_low_stock,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])


def reject_low_stock_query_parameters(request: Request) -> None:
    if request.query_params:
        raise RequestValidationError([
            {
                "type": "extra_forbidden",
                "loc": ("query", name),
                "msg": "Query parameters are not supported for this assessment.",
                "input": request.query_params.getlist(name),
            }
            for name in request.query_params
        ])


@router.get(
    "/{restaurant_id}/inventory/low-stock",
    response_model=InventoryLowStockRead,
    dependencies=[Depends(reject_low_stock_query_parameters)],
    summary="Assess saved inventory against configured low-stock thresholds",
    description=(
        "Read-only assessment of all restaurant ingredients, including inactive "
        "ingredients and missing stock or thresholds. Saved timestamps do not "
        "certify freshness or ledger reconciliation; this does not configure "
        "thresholds, reserve stock or assess planned demand."
    ),
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to assess inventory low stock"},
    },
)
def read_inventory_low_stock(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> InventoryLowStockRead:
    try:
        report = get_inventory_low_stock(session, restaurant_id)
    except (SQLAlchemyError, InventoryLowStockConsistencyError) as exc:
        logger.error("Inventory low-stock assessment failed (%s)", type(exc).__name__, exc_info=False)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to assess inventory low stock.",
        ) from None
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return report
