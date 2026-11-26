"""Authenticated saved-sales summary; never fall back to the legacy API."""
import logging
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse

from app.api.auth import bearer_credential, run_context_read
from app.models import MenuItem, Order, OrderItem, Restaurant, User, UserIdentityLink
from app.schemas.saved_sales import SavedSalesQuery, SavedSalesSummaryRead
from app.services.dashboard_summary import DashboardSummaryConsistencyError
from app.services.saved_sales import SavedSalesError, get_saved_sales_summary

logger = logging.getLogger(__name__)
_IDENTIFIER = TypeAdapter(Annotated[int, Field(gt=0, le=2147483647)])
_BOUND_MODELS = (UserIdentityLink, User, Restaurant, Order, OrderItem, MenuItem)
_DETAILS = {
    401: "Authentication required.", 403: "Access denied.",
    422: "Unsupported saved-sales request input.",
    500: "Unable to read saved sales summary.", 503: "Saved sales summary unavailable.",
}
_PARAMETERS = [
    {"name": "restaurant_id", "in": "path", "required": True,
     "schema": {"type": "integer", "minimum": 1, "maximum": 2147483647}},
    *[{"name": name, "in": "query", "required": True,
       "schema": {"type": "string", "format": "date"}}
      for name in ("start_date", "end_date")],
]


def _response(status, body):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(body, status_code=status, headers=headers)


def _error(status):
    return _response(status, {"detail": _DETAILS[status]})


def _read(token, runtime, session_factory, path_params, query_string):
    def read_summary(session, context):
        if context.user.role not in {"owner", "manager"}:
            return _error(403)
        try:
            restaurant_id = _IDENTIFIER.validate_python(path_params["restaurant_id"])
        except ValidationError:
            return _error(422)
        if restaurant_id != context.restaurant.id:
            return _error(403)
        query = QueryParams(query_string)
        if any(name not in {"start_date", "end_date"} or len(query.getlist(name)) != 1
               for name in query):
            return _error(422)
        try:
            period = SavedSalesQuery.model_validate(dict(query))
        except ValidationError:
            return _error(422)
        session.rollback()  # End admission before the service owns its read snapshot.
        try:
            summary = SavedSalesSummaryRead.model_validate(
                get_saved_sales_summary(session, restaurant_id, period))
            if (summary.restaurant_id != restaurant_id or summary.start_date != period.start_date
                    or summary.end_date != period.end_date):
                raise SavedSalesError("inconsistent_snapshot")
        except SavedSalesError as exc:
            if exc.code == "invalid_period":
                return _error(422)
            return _error(503 if exc.code == "capacity_exceeded" else 500)
        except SQLAlchemyError as exc:
            logger.error("Saved sales read failed (%s)", type(exc).__name__)
            code = getattr(getattr(exc, "orig", None), "sqlstate", None)
            return _error(503 if code in {"57014", "55P03"} else 500)
        except (ValidationError, DashboardSummaryConsistencyError) as exc:
            logger.error("Saved sales read failed (%s)", type(exc).__name__)
            return _error(500)
        return _response(200, summary.model_dump(mode="json"))

    return run_context_read(token, runtime, session_factory, read_summary,
                            error_response=_error, bound_models=_BOUND_MODELS)


def create_saved_sales_router(*, auth_runtime=None, auth_session_factory=None):
    router = APIRouter(prefix="/api/v1/restaurants", tags=["sales"])

    @router.get(
        "/{restaurant_id}/sales/saved-summary", response_model=SavedSalesSummaryRead,
        summary="Summarize saved completed order lines over at most 31 local days",
        description=(
            "Active same-restaurant owner or manager required. Exact saved line subtotals; "
            "no verified POS coverage, Toast reconciliation, tax, tips or refund accounting. "
            "Capacity refusals never return partial totals."
        ),
        responses={status: {"description": detail} for status, detail in _DETAILS.items()},
        openapi_extra={"parameters": _PARAMETERS},
    )
    async def read_saved_sales(request: Request):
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
