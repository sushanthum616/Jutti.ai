"""Authenticated same-restaurant saved orders, independent of the legacy orders API."""

import logging
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse

from app.api.auth import bearer_credential, run_context_read
from app.models import Order, Restaurant, User, UserIdentityLink
from app.schemas.saved_orders import SavedOrdersRead
from app.services.saved_orders import SavedOrdersInconsistent, get_saved_orders_page

logger = logging.getLogger(__name__)
_IDENTIFIER = TypeAdapter(Annotated[int, Field(gt=0, le=2147483647)])
_LIMIT = TypeAdapter(Annotated[int, Field(ge=1, le=100)])
_BOUND_MODELS = (UserIdentityLink, User, Restaurant, Order)
_DETAILS = {
    401: "Authentication required.", 403: "Access denied.",
    422: "Unsupported saved-order request input.",
    500: "Unable to read saved orders.", 503: "Authentication service unavailable.",
}
_PARAMETERS = [
    {"name": "restaurant_id", "in": "path", "required": True,
     "schema": {"type": "integer", "minimum": 1, "maximum": 2147483647}},
    {"name": "limit", "in": "query", "required": False,
     "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50}},
    {"name": "before_order_id", "in": "query", "required": False,
     "schema": {"type": "integer", "minimum": 1, "maximum": 2147483647}},
]


def _response(status, body):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(body, status_code=status, headers=headers)


def _error(status):
    return _response(status, {"detail": _DETAILS[status]})


def _read(token, runtime, session_factory, path_params, query_string):
    def read_page(session, context):
        if context.user.role not in {"owner", "manager"}:
            return _error(403)
        try:
            restaurant_id = _IDENTIFIER.validate_python(path_params["restaurant_id"])
        except ValidationError:
            return _error(422)
        if restaurant_id != context.restaurant.id:
            return _error(403)
        query = QueryParams(query_string)
        if any(name not in {"limit", "before_order_id"} or len(query.getlist(name)) != 1
               for name in query):
            return _error(422)
        try:
            limit = _LIMIT.validate_python(query.get("limit", 50))
            before = query.get("before_order_id")
            if before is not None:
                before = _IDENTIFIER.validate_python(before)
        except ValidationError:
            return _error(422)
        try:
            page = SavedOrdersRead.model_validate(get_saved_orders_page(
                session, restaurant_id, limit=limit, before_order_id=before))
            if (page.restaurant_id != restaurant_id or page.limit != limit
                    or (before is not None and any(order.id >= before for order in page.orders))):
                raise SavedOrdersInconsistent()
        except (SQLAlchemyError, ValidationError, SavedOrdersInconsistent) as exc:
            logger.error("Saved order read failed (%s)", type(exc).__name__)
            return _error(500)
        return _response(200, page.model_dump(mode="json"))

    return run_context_read(token, runtime, session_factory, read_page,
                            error_response=_error, bound_models=_BOUND_MODELS)


def create_saved_orders_router(*, auth_runtime=None, auth_session_factory=None):
    router = APIRouter(prefix="/api/v1/restaurants", tags=["orders"])

    @router.get(
        "/{restaurant_id}/orders/saved", response_model=SavedOrdersRead,
        summary="Read a bounded page of saved operational orders",
        description=(
            "Active same-restaurant owner or manager required. Descending saved IDs are not "
            "event chronology. Pages are not an immutable snapshot or a claim of POS coverage. "
            "No items, totals, staff identifiers or external-source mapping are returned."
        ),
        responses={status: {"description": detail} for status, detail in _DETAILS.items()},
        openapi_extra={"parameters": _PARAMETERS},
    )
    async def read_saved_orders(request: Request):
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
