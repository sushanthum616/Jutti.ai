import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas import RecipeItemRead
from app.services.recipe_items import (
    RecipeConsistencyError,
    RecipeMenuItemNotFoundError,
    RecipeRestaurantNotFoundError,
    list_menu_item_recipe,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["recipes"])


@router.get(
    "/{restaurant_id}/menu-items/{menu_item_id}/recipe-items",
    response_model=list[RecipeItemRead],
    responses={
        404: {"description": "Restaurant or menu item not found"},
        500: {"description": "Unable to list recipe items"},
    },
)
def list_menu_item_recipe_endpoint(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    menu_item_id: Annotated[int, Path(gt=0, le=2147483647)],
    session: Annotated[Session, Depends(get_db)],
) -> list[RecipeItemRead]:
    try:
        return list_menu_item_recipe(session, restaurant_id, menu_item_id)
    except RecipeRestaurantNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found."
        ) from None
    except RecipeMenuItemNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found."
        ) from None
    except (SQLAlchemyError, RecipeConsistencyError) as exc:
        logger.error("Recipe listing failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list recipe items.",
        ) from None
