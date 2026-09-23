import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import MenuItemRead
from app.services.menu_items import list_restaurant_menu_items

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["menu-items"])


@router.get(
    "/{restaurant_id}/menu-items",
    response_model=list[MenuItemRead],
    responses={
        404: {"description": "Restaurant not found"},
        500: {"description": "Unable to list menu items"},
    },
)
def list_restaurant_menu_items_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[MenuItemRead]:
    try:
        menu_items = list_restaurant_menu_items(session, restaurant_id)
    except SQLAlchemyError as exc:
        logger.error("Menu item listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list menu items.",
        ) from None
    if menu_items is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return menu_items
