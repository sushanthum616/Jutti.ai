import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import InventoryRead
from app.services.inventory import list_restaurant_inventory

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])


@router.get(
    "/{restaurant_id}/inventory",
    response_model=list[InventoryRead],
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to list inventory"},
    },
)
def list_restaurant_inventory_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[InventoryRead]:
    try:
        inventory = list_restaurant_inventory(session, restaurant_id)
    except SQLAlchemyError as exc:
        logger.error("Inventory listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list inventory.",
        ) from None
    if inventory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return inventory
