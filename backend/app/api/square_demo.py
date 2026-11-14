"""Protected order summary for the locally configured Square Sandbox demo."""

from collections.abc import Mapping
from datetime import date
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse

from app.api.auth import bearer_credential, run_context_read
from app.core.square_demo_config import SquareDemoConnection
from app.models import Restaurant, User, UserIdentityLink
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.restaurant import RestaurantCurrency, RestaurantTimezone
from app.services.square_sandbox_preview import SquareSandboxPreviewError, preview_square_sandbox_orders


PREVIEW_PATH = "/api/v1/pos/square-sandbox/preview"
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DETAILS = {
    401: "Authentication required.",
    403: "Access denied.",
    404: "Square Sandbox is not configured for this restaurant.",
    422: "Supply exactly one date in YYYY-MM-DD format.",
    500: "Unable to prepare the Square Sandbox preview.",
    502: "Square Sandbox preview unavailable.",
    503: "Authentication service unavailable.",
}


class SquareSandboxPreviewRead(BaseModel):
    source: Literal["square_sandbox"] = "square_sandbox"
    restaurant_id: IngredientIdentifier
    local_date: date
    timezone: RestaurantTimezone
    currency: RestaurantCurrency
    completed_order_count: Annotated[int, Field(ge=0)]
    square_order_total_minor_units: Annotated[str, Field(pattern=r"^[0-9]+$")]


def _error(status: int) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse({"detail": _DETAILS[status]}, status_code=status, headers=headers)


def _admit(token, runtime, factory, connections):
    def select_connection(_session, context):
        if context.user.role not in {"owner", "manager"}:
            return _error(403)
        connection = connections.get(context.restaurant.id)
        if connection is None:
            return _error(404)
        if connection.currency != context.restaurant.currency:
            return _error(500)
        return connection

    # The connection is immutable and detached. No Square I/O until DB cleanup succeeds.
    return run_context_read(
        token, runtime, factory, select_connection,
        error_response=_error, bound_models=(UserIdentityLink, User, Restaurant),
    )


def _preview(connection: SquareDemoConnection, local_date: date) -> JSONResponse:
    try:
        result = preview_square_sandbox_orders(
            access_token=connection.access_token.get_secret_value(),
            location_id=connection.location_id,
            local_date=local_date,
            timezone_name=connection.timezone,
            currency=connection.currency,
        )
    except SquareSandboxPreviewError:
        return _error(502)
    if (result.location_id != connection.location_id or result.local_date != local_date
            or result.timezone != connection.timezone or result.currency != connection.currency):
        return _error(502)
    payload = SquareSandboxPreviewRead(
        restaurant_id=connection.restaurant_id,
        local_date=result.local_date,
        timezone=result.timezone,
        currency=result.currency,
        completed_order_count=result.order_count,
        square_order_total_minor_units=str(result.square_order_total_minor_units),
    )
    return JSONResponse(payload.model_dump(mode="json"), headers={"Cache-Control": "no-store"})


def create_square_demo_router(
    *, auth_runtime, auth_session_factory, connections: Mapping[int, SquareDemoConnection]
) -> APIRouter:
    configured = dict(connections)
    if any(key != row.restaurant_id for key, row in configured.items()):
        raise ValueError("Invalid Square Sandbox restaurant mapping.")
    router = APIRouter(tags=["pos"])

    @router.get(
        PREVIEW_PATH,
        response_model=SquareSandboxPreviewRead,
        summary="Preview completed Square Sandbox orders for the signed-in restaurant",
        responses={code: {"description": detail} for code, detail in _DETAILS.items()},
        openapi_extra={"parameters": [{
            "name": "date", "in": "query", "required": True,
            "schema": {"type": "string", "format": "date"},
        }]},
    )
    async def square_sandbox_preview(request: Request):
        token = bearer_credential(request.scope["headers"])
        if token is None:
            return _error(401)
        try:
            admitted = await run_in_threadpool(
                _admit, token, auth_runtime, auth_session_factory, configured,
            )
        except Exception:
            return _error(500)
        if isinstance(admitted, JSONResponse):
            return admitted
        query = QueryParams(request.scope["query_string"]).multi_items()
        if len(query) != 1 or query[0][0] != "date" or not _DATE.fullmatch(query[0][1]):
            return _error(422)
        try:
            local_date = date.fromisoformat(query[0][1])
            if local_date == date.max:
                return _error(422)
            async for chunk in request.stream():
                if chunk:
                    return _error(422)
        except Exception:
            return _error(422)
        try:
            return await run_in_threadpool(_preview, admitted, local_date)
        except Exception:
            return _error(500)

    return router
