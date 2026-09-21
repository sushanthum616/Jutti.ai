import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import RestaurantCreate, RestaurantRead, RestaurantUpdate
from app.services.restaurants import (
    RestaurantInUseError,
    create_restaurant,
    delete_restaurant,
    get_restaurant,
    list_restaurants,
    update_restaurant,
)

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


@router.get(
    "/{restaurant_id}",
    response_model=RestaurantRead,
    responses={404: {"description": "Restaurant not found"}},
)
def get_restaurant_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> RestaurantRead:
    try:
        restaurant = get_restaurant(session, restaurant_id)
    except SQLAlchemyError as exc:
        logger.error("Restaurant lookup failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve restaurant.",
        ) from None
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return restaurant


@router.patch(
    "/{restaurant_id}",
    response_model=RestaurantRead,
    responses={404: {"description": "Restaurant not found"}},
)
def update_restaurant_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    payload: RestaurantUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> RestaurantRead:
    try:
        restaurant = update_restaurant(session, restaurant_id, payload)
    except SQLAlchemyError as exc:
        logger.error("Restaurant update failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update restaurant.",
        ) from None
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return restaurant


@router.delete(
    "/{restaurant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={
        404: {"description": "Restaurant not found"},
        409: {"description": "Restaurant has related records"},
    },
)
def delete_restaurant_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    try:
        deleted = delete_restaurant(session, restaurant_id)
    except RestaurantInUseError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a restaurant with related records.",
        ) from None
    except SQLAlchemyError as exc:
        logger.error("Restaurant deletion failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete restaurant.",
        ) from None
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
