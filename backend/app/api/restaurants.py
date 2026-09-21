import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import RestaurantCreate, RestaurantRead
from app.services.restaurants import create_restaurant, list_restaurants

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["restaurants"])


@router.post("", response_model=RestaurantRead, status_code=status.HTTP_201_CREATED)
def create_restaurant_endpoint(
    payload: RestaurantCreate,
    session: Annotated[Session, Depends(get_db)],
) -> RestaurantRead:
    try:
        return create_restaurant(session, payload)
    except SQLAlchemyError as exc:
        # SQLAlchemy messages may contain connection details or parameter values.
        logger.error("Restaurant creation failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create restaurant.",
        ) from None


@router.get("", response_model=list[RestaurantRead])
def list_restaurants_endpoint(
    session: Annotated[Session, Depends(get_db)],
) -> list[RestaurantRead]:
    try:
        return list_restaurants(session)
    except SQLAlchemyError as exc:
        logger.error("Restaurant listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list restaurants.",
        ) from None
