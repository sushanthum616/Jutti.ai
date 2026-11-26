"""Read-only daily sales for the development-data demo.

Included only by create_legacy_development_app(); the supported authenticated
app does not expose it and nothing falls back to it from signed-in mode.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dashboard_summary import reject_repeated_query_parameters
from app.api.dependencies import get_db
from app.schemas import DashboardSummaryQuery
from app.schemas.daily_sales import DailySalesRead
from app.services.daily_sales import DailySalesConsistencyError, get_daily_sales

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["demo sales"])


@router.get(
    "/{restaurant_id}/sales/daily",
    response_model=DailySalesRead,
    dependencies=[Depends(reject_repeated_query_parameters)],
    summary="Daily completed sales for a date range (development-data demo)",
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to load daily sales"},
    },
)
def read_daily_sales(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    period: Annotated[DashboardSummaryQuery, Query()],
    session: Annotated[Session, Depends(get_db)],
) -> DailySalesRead:
    try:
        daily = get_daily_sales(session, restaurant_id, period)
    except (SQLAlchemyError, DailySalesConsistencyError) as exc:
        logger.error("Daily sales failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load daily sales.",
        ) from None
    if daily is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")
    return daily
