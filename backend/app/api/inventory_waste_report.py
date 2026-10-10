"""Read recorded gross waste; never modifies inventory or nets corrections."""
import logging
from decimal import DecimalException
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas.inventory_waste_report import InventoryWasteReportQuery, InventoryWasteReportRead
from app.services.inventory_movement_history import InventoryMovementHistoryError
from app.services.inventory_reconciliation import InventoryReconciliationError
from app.services.inventory_waste_report import InventoryWasteReportError, get_inventory_waste_report

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])


def validate_waste_report_query_parameters(request: Request) -> None:
    errors = []
    for name in request.query_params:
        values = request.query_params.getlist(name)
        if name not in {"start_date", "end_date"} or len(values) != 1:
            errors.append({"type": "extra_forbidden", "loc": ("query", name),
                           "msg": "Only one start_date and one end_date are supported.", "input": values})
    if errors:
        raise RequestValidationError(errors)


@router.get(
    "/{restaurant_id}/ingredients/{ingredient_id}/inventory/waste",
    response_model=InventoryWasteReportRead,
    dependencies=[Depends(validate_waste_report_query_parameters)],
    summary="Read gross recorded ingredient waste before corrections",
    description=(
        "Explicit restaurant-local dates select original waste by recorded transaction time. "
        "Gross is not physical loss or net stock deduction. Reversal counts describe the "
        "current snapshot, not period reversal activity. Missing ledger coverage stays "
        "distinct from zero. This trusted local read does not authorize stock writes."
    ),
    responses={404: {"description": "Ingredient not found in restaurant scope"},
               500: {"description": "Unable to read recorded inventory waste"}},
)
def read_inventory_waste_report(
    restaurant_id: Annotated[int, Path(gt=0, le=2147483647)],
    ingredient_id: Annotated[int, Path(gt=0, le=2147483647)],
    period: Annotated[InventoryWasteReportQuery, Query()],
    session: Annotated[Session, Depends(get_db)],
) -> InventoryWasteReportRead:
    try:
        return get_inventory_waste_report(session, restaurant_id, ingredient_id, period)
    except (
        InventoryWasteReportError, InventoryMovementHistoryError,
        InventoryReconciliationError, SQLAlchemyError, ValidationError,
        DecimalException, OverflowError,
    ) as exc:
        if isinstance(exc, (InventoryWasteReportError, InventoryMovementHistoryError,
                            InventoryReconciliationError)) and exc.code == "ingredient_not_found":
            raise HTTPException(status_code=404, detail="Ingredient not found.") from None
        logger.error("Recorded inventory waste read failed (%s)", type(exc).__name__, exc_info=False)
        raise HTTPException(status_code=500, detail="Unable to read recorded inventory waste.") from None
