"""Read-only HTTP boundary for the restaurant dashboard sales summary."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import DashboardSummaryQuery, DashboardSummaryRead
from app.services.dashboard_summary import (
    DashboardSummaryConsistencyError,
    get_dashboard_summary,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["dashboard"])


def reject_repeated_query_parameters(request: Request) -> None:
    # Query models receive scalar values after extraction; detect repetition
    # while the original multidict is still available, even for identical values.
    errors = [
        {
            "type": "value_error",
            "loc": ("query", name),
            "msg": "Query parameter must be supplied only once.",
            "input": request.query_params.getlist(name),
        }
        for name in request.query_params
        if len(request.query_params.getlist(name)) > 1
    ]
    if errors:
        raise RequestValidationError(errors)


@router.get(
    "/{restaurant_id}/dashboard/summary",
    response_model=DashboardSummaryRead,
    dependencies=[Depends(reject_repeated_query_parameters)],
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to load dashboard summary"},
    },
)
def read_dashboard_summary(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    period: Annotated[DashboardSummaryQuery, Query()],
    session: Annotated[Session, Depends(get_db)],
) -> DashboardSummaryRead:
    try:
        summary = get_dashboard_summary(session, restaurant_id, period)
    except (SQLAlchemyError, DashboardSummaryConsistencyError) as exc:
        logger.error("Dashboard summary failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load dashboard summary.",
        ) from None
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return summary
