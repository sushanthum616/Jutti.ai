"""Read-only HTTP boundary for current-recipe ingredient usage estimates."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dashboard_summary import reject_repeated_query_parameters
from app.api.dependencies import get_db
from app.schemas import IngredientConsumptionQuery, IngredientConsumptionRead
from app.services.ingredient_consumption import (
    IngredientConsumptionConsistencyError,
    get_ingredient_consumption,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])


@router.get(
    "/{restaurant_id}/inventory/consumption",
    response_model=IngredientConsumptionRead,
    dependencies=[Depends(reject_repeated_query_parameters)],
    summary="Estimate ingredient usage from completed orders and current recipes",
    description=(
        "Read-only estimate in each ingredient's canonical unit. Recipes are not "
        "versioned: this is not historical stock consumption or an inventory deduction."
    ),
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to load ingredient consumption"},
    },
)
def read_ingredient_consumption(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    period: Annotated[IngredientConsumptionQuery, Query()],
    session: Annotated[Session, Depends(get_db)],
) -> IngredientConsumptionRead:
    try:
        report = get_ingredient_consumption(session, restaurant_id, period)
    except (SQLAlchemyError, IngredientConsumptionConsistencyError) as exc:
        logger.error("Ingredient consumption failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load ingredient consumption.",
        ) from None
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return report
