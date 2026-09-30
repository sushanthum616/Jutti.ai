"""Non-persistent HTTP preview of ingredient requirements versus saved stock."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import InventoryShortageRead, InventoryShortageRequest
from app.services.inventory_shortage import (
    InventoryShortageConsistencyError,
    InventoryShortageMenuNotFoundError,
    get_inventory_shortages,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])


def reject_preview_query_parameters(request: Request) -> None:
    # The plan belongs in the JSON body. Do not silently accept dates, forecasts,
    # stock overrides or a second restaurant selection in the query string.
    if request.query_params:
        raise RequestValidationError([
            {
                "type": "extra_forbidden",
                "loc": ("query", name),
                "msg": "Query parameters are not supported for this preview.",
                "input": request.query_params.getlist(name),
            }
            for name in request.query_params
        ])


@router.post(
    "/{restaurant_id}/inventory/shortages/preview",
    response_model=InventoryShortageRead,
    dependencies=[Depends(reject_preview_query_parameters)],
    summary="Preview ingredient shortages for an explicit menu-item plan",
    description=(
        "Non-persistent calculation using current recipes and saved inventory. "
        "Missing stock is unknown, not zero. This is not an ML forecast, reservation "
        "or stock deduction; saved timestamps do not guarantee current availability."
    ),
    responses={
        404: {"description": "Restaurant or a planned menu item not found"},
        500: {"description": "Unable to calculate inventory shortages"},
    },
)
def preview_inventory_shortages(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    payload: InventoryShortageRequest,
    session: Annotated[Session, Depends(get_db)],
) -> InventoryShortageRead:
    try:
        report = get_inventory_shortages(session, restaurant_id, payload)
    except InventoryShortageMenuNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more planned menu items were not found in this restaurant.",
        ) from None
    except (SQLAlchemyError, InventoryShortageConsistencyError) as exc:
        logger.error("Inventory shortage preview failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to calculate inventory shortages.",
        ) from None
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return report
