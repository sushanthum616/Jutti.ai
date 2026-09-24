import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import OrderItemRead
from app.services.order_items import (
    OrderItemConsistencyError,
    OrderItemOrderNotFoundError,
    OrderItemRestaurantNotFoundError,
    list_order_items,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["order-items"])


@router.get(
    "/{restaurant_id}/orders/{order_id}/items",
    response_model=list[OrderItemRead],
    responses={
        404: {"description": "Restaurant or order not found"},
        500: {"description": "Unable to list order items"},
    },
)
def list_order_items_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    order_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[OrderItemRead]:
    try:
        return list_order_items(session, restaurant_id, order_id)
    except OrderItemRestaurantNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found."
        ) from None
    except OrderItemOrderNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Order not found."
        ) from None
    except (SQLAlchemyError, OrderItemConsistencyError) as exc:
        logger.error("Order item listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list order items.",
        ) from None
