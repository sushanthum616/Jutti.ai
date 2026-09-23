import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import ExpenseRead
from app.services.expenses import list_restaurant_expenses

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["expenses"])


@router.get(
    "/{restaurant_id}/expenses",
    response_model=list[ExpenseRead],
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to list expenses"},
    },
)
def list_restaurant_expenses_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[ExpenseRead]:
    try:
        expenses = list_restaurant_expenses(session, restaurant_id)
    except SQLAlchemyError as exc:
        logger.error("Expense listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list expenses.",
        ) from None
    if expenses is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return expenses
