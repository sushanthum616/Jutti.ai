"""Private ingredient movement history and saved-balance reconciliation."""

import logging
from decimal import DecimalException
from typing import Annotated

from fastapi import APIRouter, Request
from fastapi.encoders import jsonable_encoder
from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse

from app.api.auth import bearer_credential, run_context_read
from app.models import Ingredient, Inventory, InventoryMovement, InventoryOperation, Restaurant, User, UserIdentityLink
from app.schemas.inventory_movement_history import InventoryMovementHistoryRead
from app.services.inventory_movement_history import (
    InventoryMovementHistoryError, get_inventory_movement_history,
)
from app.services.inventory_reconciliation import InventoryReconciliationError

logger = logging.getLogger(__name__)
_IDENTIFIER = TypeAdapter(Annotated[int, Field(gt=0, le=2147483647)])
_LIMIT = TypeAdapter(Annotated[int, Field(ge=1, le=100)])
_BOUND_MODELS = (UserIdentityLink, User, Restaurant, Ingredient, Inventory,
                 InventoryMovement, InventoryOperation)
_DETAILS = {
    401: "Authentication required.",
    403: "Access denied.",
    404: "Ingredient not found.",
    500: "Unable to read inventory movement history.",
    503: "Authentication service unavailable.",
}
_PARAMETERS = [
    {"name": "restaurant_id", "in": "path", "required": True,
     "schema": {"type": "integer", "minimum": 1, "maximum": 2147483647}},
    {"name": "ingredient_id", "in": "path", "required": True,
     "schema": {"type": "integer", "minimum": 1, "maximum": 2147483647}},
    {"name": "limit", "in": "query", "required": False,
     "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50}},
    {"name": "before_movement_id", "in": "query", "required": False,
     "schema": {"type": "integer", "minimum": 1, "maximum": 2147483647}},
]


def _response(status, body):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(body, status_code=status, headers=headers)


def _error(status):
    return _response(status, {"detail": _DETAILS[status]})


def _parse(adapter, value, location, name, errors):
    try:
        return adapter.validate_python(value)
    except ValidationError as exc:
        errors.extend(dict(error, loc=[location, name, *error["loc"]])
                      for error in exc.errors(include_url=False))
        return None


def _page_arguments(raw_ingredient_id, query_string, errors):
    query = QueryParams(query_string)
    for name in query:
        values = query.getlist(name)
        if name not in {"limit", "before_movement_id"} or len(values) != 1:
            errors.append({
                "type": "extra_forbidden", "loc": ["query", name],
                "msg": "Only one limit and one before_movement_id are supported.",
                "input": values,
            })
    ingredient_id = _parse(_IDENTIFIER, raw_ingredient_id, "path", "ingredient_id", errors)
    limit = _parse(_LIMIT, query.get("limit", 50), "query", "limit", errors)
    before = query.get("before_movement_id")
    if before is not None:
        before = _parse(_IDENTIFIER, before, "query", "before_movement_id", errors)
    return ingredient_id, limit, before


def _read(token, runtime, session_factory, path_params, query_string):
    def history(session, context):
        if context.user.role not in {"owner", "manager"}:
            return _error(403)
        errors = []
        restaurant_id = _parse(_IDENTIFIER, path_params["restaurant_id"],
                               "path", "restaurant_id", errors)
        if restaurant_id is not None and restaurant_id != context.restaurant.id:
            return _error(403)
        ingredient_id, limit, before = _page_arguments(
            path_params["ingredient_id"], query_string, errors)
        if errors:
            return _response(422, {"detail": jsonable_encoder(errors)})

        # Authorization is decided at admission. End its read transaction so the
        # history service can establish its own read-only repeatable snapshot.
        session.rollback()
        try:
            report = get_inventory_movement_history(
                session, restaurant_id, ingredient_id, limit=limit, before_movement_id=before)
            report = InventoryMovementHistoryRead.model_validate(report)
        except (InventoryMovementHistoryError, InventoryReconciliationError) as exc:
            if exc.code == "ingredient_not_found":
                return _error(404)
            logger.error("Inventory movement history read failed (%s)", type(exc).__name__)
            return _error(500)
        except (SQLAlchemyError, ValidationError, DecimalException) as exc:
            logger.error("Inventory movement history read failed (%s)", type(exc).__name__)
            return _error(500)
        if (report.restaurant_id, report.ingredient_id) != (restaurant_id, ingredient_id):
            return _error(500)
        return _response(200, report.model_dump(mode="json"))

    return run_context_read(token, runtime, session_factory, history,
                            error_response=_error, bound_models=_BOUND_MODELS)


def create_inventory_movement_history_router(*, auth_runtime=None, auth_session_factory=None):
    router = APIRouter(prefix="/api/v1/restaurants", tags=["inventory"])

    @router.get(
        "/{restaurant_id}/ingredients/{ingredient_id}/inventory/history",
        response_model=InventoryMovementHistoryRead,
        summary="Read ingredient movements and reconcile the saved balance",
        description=(
            "Requires a verified access token and an active same-restaurant owner or manager. "
            "Each page uses a read-only history snapshot. Movement IDs and recorded timestamps "
            "do not certify physical-event chronology."
        ),
        responses={**{status: {"description": detail} for status, detail in _DETAILS.items()},
                   422: {"description": "Invalid path or pagination input"}},
        openapi_extra={"parameters": _PARAMETERS},
    )
    async def read_inventory_movement_history(request: Request):
        token = bearer_credential(request.scope["headers"])
        if token is None:
            return _error(401)
        try:
            return await run_in_threadpool(
                _read, token, auth_runtime, auth_session_factory,
                request.path_params, request.scope["query_string"])
        except Exception:
            return _error(500)

    return router
