import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import OrderRead
from app.services.orders import list_restaurant_orders

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["orders"])


@router.get(
    "/{restaurant_id}/orders",
    response_model=list[OrderRead],
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to list orders"},
    },
)
def list_restaurant_orders_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[OrderRead]:
    try:
        orders = list_restaurant_orders(session, restaurant_id)
    except SQLAlchemyError as exc:
        logger.error("Order listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list orders.",
        ) from None
    if orders is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return orders
