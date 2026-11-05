"""Private owner/manager read of saved stock and configured thresholds."""
import logging
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse

from app.api.auth import bearer_credential, run_context_read
from app.models import Ingredient, Inventory, InventoryThreshold, Restaurant, User, UserIdentityLink
from app.schemas.inventory_low_stock import InventoryLowStockRead
from app.services.inventory_low_stock import InventoryLowStockConsistencyError, get_inventory_low_stock

logger = logging.getLogger(__name__)
_IDENTIFIER = TypeAdapter(Annotated[int, Field(gt=0, le=2147483647)])
_BOUND_MODELS = (UserIdentityLink, User, Restaurant, Ingredient, Inventory, InventoryThreshold)
_DETAILS = {
    401: "Authentication required.", 403: "Access denied.",
    404: "Restaurant not found.", 422: "Unsupported request input.",
    500: "Unable to assess inventory low stock.",
    503: "Authentication service unavailable.",
}


def _error(status):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse({"detail": _DETAILS[status]}, status_code=status, headers=headers)


def _read(token, runtime, session_factory, raw_restaurant_id, query_string):
    def assess(session, context):
        if context.user.role not in {"owner", "manager"}:
            return _error(403)
        try:
            restaurant_id = _IDENTIFIER.validate_python(raw_restaurant_id)
        except ValidationError:
            return _error(422)
        if restaurant_id != context.restaurant.id:
            return _error(403)
        if QueryParams(query_string):
            return _error(422)
        try:
            report = get_inventory_low_stock(session, restaurant_id)
        except (SQLAlchemyError, InventoryLowStockConsistencyError) as exc:
            logger.error("Inventory low-stock assessment failed (%s)",
                         type(exc).__name__, exc_info=False)
            return _error(500)
        if report is None:
            return _error(404)
        report = InventoryLowStockRead.model_validate(report)
        if report.restaurant_id != restaurant_id:
            return _error(500)
        return JSONResponse(report.model_dump(mode="json"),
                            headers={"Cache-Control": "no-store"})

    return run_context_read(token, runtime, session_factory, assess,
                            error_response=_error, bound_models=_BOUND_MODELS)


def create_inventory_low_stock_router(*, auth_runtime=None, auth_session_factory=None):
    """Capture the same explicit runtime/fresh single-Engine factory as /me.

    There is no legacy fallback. No body is read; its contents remain ignored.
    Requests are admitted at their context lookup snapshot, not under read locks.
    """
    router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])

    @router.get(
        "/{restaurant_id}/inventory/low-stock",
        response_model=InventoryLowStockRead,
        summary="Read configured low-stock assessment for the authenticated restaurant",
        description=(
            "Send Authorization: Bearer <access-token>. Requires a verified access token "
            "and active same-restaurant owner/manager. "
            "Read-only assessment includes inactive and missing-fact ingredients. "
            "Authentication and scope checks precede report access; GET bodies are ignored. "
            "No threshold configuration, stock reservation or demand forecast."
        ),
        responses={code: {"description": detail} for code, detail in _DETAILS.items()},
        openapi_extra={"parameters": [{
            "name": "restaurant_id", "in": "path", "required": True,
            "schema": {"type": "integer", "exclusiveMinimum": 0, "maximum": 2147483647},
        }]},
    )
    async def read_inventory_low_stock(request: Request):
        token = bearer_credential(request.scope["headers"])
        if token is None:
            return _error(401)
        try:
            return await run_in_threadpool(
                _read, token, auth_runtime, auth_session_factory,
                request.path_params["restaurant_id"], request.scope["query_string"],
            )
        except Exception:
            return _error(500)

    return router
