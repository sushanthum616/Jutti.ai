import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import IngredientRead
from app.services.ingredients import list_restaurant_ingredients

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["ingredients"])


@router.get(
    "/{restaurant_id}/ingredients",
    response_model=list[IngredientRead],
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to list ingredients"},
    },
)
def list_restaurant_ingredients_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[IngredientRead]:
    try:
        ingredients = list_restaurant_ingredients(session, restaurant_id)
    except SQLAlchemyError as exc:
        logger.error("Ingredient listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list ingredients.",
        ) from None
    if ingredients is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return ingredients
