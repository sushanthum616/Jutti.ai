"""Exclusive browser policies; no policy authorizes an HTTP caller."""
from collections.abc import Sequence
from typing import Annotated

from pydantic import Field, TypeAdapter, ValidationError

from starlette._utils import get_route_path
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send


_LOW_STOCK_PREFIX = "/api/v1/restaurants/"
_LOW_STOCK_SUFFIX = "/inventory/low-stock"
_PATH_ID = TypeAdapter(Annotated[int, Field(gt=0, le=2147483647)])


def _is_low_stock_path(path: str) -> bool:
    """Match one effective route segment using the existing integer grammar.

    ASGI path is already decoded; never unquote it again or impose canonical IDs.
    This selects browser policy only, not a restaurant or an authenticated actor.
    """
    if not (path.startswith(_LOW_STOCK_PREFIX) and path.endswith(_LOW_STOCK_SUFFIX)):
        return False
    identifier = path[len(_LOW_STOCK_PREFIX):-len(_LOW_STOCK_SUFFIX)]
    if "/" in identifier:
        return False
    try:
        _PATH_ID.validate_python(identifier)
    except ValidationError:
        return False
    return True


def _is_movement_history_path(path: str) -> bool:
    prefix = "/api/v1/restaurants/"
    if not path.startswith(prefix):
        return False
    parts = path[len(prefix):].split("/")
    if len(parts) != 5 or parts[1] != "ingredients" or parts[3:] != ["inventory", "history"]:
        return False
    try:
        _PATH_ID.validate_python(parts[0])
        _PATH_ID.validate_python(parts[2])
    except ValidationError:
        return False
    return True


def _is_saved_orders_path(path: str) -> bool:
    prefix, suffix = "/api/v1/restaurants/", "/orders/saved"
    if not (path.startswith(prefix) and path.endswith(suffix)):
        return False
    identifier = path[len(prefix):-len(suffix)]
    if "/" in identifier:
        return False
    try:
        _PATH_ID.validate_python(identifier)
    except ValidationError:
        return False
    return True


def _is_saved_sales_path(path: str) -> bool:
    prefix, suffix = "/api/v1/restaurants/", "/sales/saved-summary"
    if not (path.startswith(prefix) and path.endswith(suffix)):
        return False
    identifier = path[len(prefix):-len(suffix)]
    if "/" in identifier:
        return False
    try:
        _PATH_ID.validate_python(identifier)
    except ValidationError:
        return False
    return True


class ScopedCORSMiddleware:
    """Independently opt in to Bearer preflight at bounded read paths.

    Reuse routing's effective-path calculation, including root_path handling.
    Do not nest policies: a legacy layer must not approve a scoped denial.
    Standard CORS still forwards actual requests; resource authorization is
    independent. Non-HTTP scopes and default/disabled behavior pass unchanged.
    """

    def __init__(self, app: ASGIApp, *, allow_origins: Sequence[str],
                 auth_context_enabled: bool = False, low_stock_enabled: bool = False,
                 movement_history_enabled: bool = False, order_reads_enabled: bool = False,
                 saved_sales_enabled: bool = False, restaurant_verification_enabled: bool = False):
        self.legacy = CORSMiddleware(
            app, allow_origins=allow_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type"], allow_credentials=False,
        )
        self.bearer = CORSMiddleware(
            app, allow_origins=allow_origins, allow_methods=["GET"],
            allow_headers=["Content-Type", "Authorization"], allow_credentials=False,
        )
        self.restaurant_verification = CORSMiddleware(
            app, allow_origins=allow_origins, allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "Authorization"], allow_credentials=False,
        )
        self.restaurant_verification_enabled = restaurant_verification_enabled
        self.auth_context_enabled = auth_context_enabled
        self.low_stock_enabled = low_stock_enabled
        self.movement_history_enabled = movement_history_enabled
        self.order_reads_enabled = order_reads_enabled
        self.saved_sales_enabled = saved_sales_enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        policy = self.legacy
        if scope["type"] == "http":
            path = get_route_path(scope)
            if ((self.auth_context_enabled and path == "/api/v1/auth/me")
                    or (self.low_stock_enabled and _is_low_stock_path(path))
                    or (self.movement_history_enabled and _is_movement_history_path(path))
                    or (self.order_reads_enabled and _is_saved_orders_path(path))
                    or (self.saved_sales_enabled and _is_saved_sales_path(path))):
                policy = self.bearer
            if (self.restaurant_verification_enabled
                    and path == "/api/v1/onboarding/restaurant-verification"):
                policy = self.restaurant_verification
        await policy(scope, receive, send)
