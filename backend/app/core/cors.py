"""Exclusive browser policies; no policy authorizes an HTTP caller."""
from collections.abc import Sequence
from typing import Annotated

from pydantic import Field, TypeAdapter, ValidationError

from starlette._utils import get_route_path
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send


_LOW_STOCK_PREFIX = "/api/v1/restaurants/"
_LOW_STOCK_SUFFIX = "/inventory/low-stock"
_RESTAURANT_ID = TypeAdapter(Annotated[int, Field(gt=0, le=2147483647)])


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
        _RESTAURANT_ID.validate_python(identifier)
    except ValidationError:
        return False
    return True


class ScopedCORSMiddleware:
    """Independently opt in to Bearer preflight at two bounded read paths.

    Reuse routing's effective-path calculation, including root_path handling.
    Do not nest policies: a legacy layer must not approve a scoped denial.
    Standard CORS still forwards actual requests; resource authorization is
    independent. Non-HTTP scopes and default/disabled behavior pass unchanged.
    """

    def __init__(self, app: ASGIApp, *, allow_origins: Sequence[str],
                 auth_context_enabled: bool = False, low_stock_enabled: bool = False):
        self.legacy = CORSMiddleware(
            app, allow_origins=allow_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type"], allow_credentials=False,
        )
        self.context = CORSMiddleware(
            app, allow_origins=allow_origins, allow_methods=["GET"],
            allow_headers=["Content-Type", "Authorization"], allow_credentials=False,
        ) if auth_context_enabled else None
        self.low_stock = CORSMiddleware(
            app, allow_origins=allow_origins, allow_methods=["GET"],
            allow_headers=["Content-Type", "Authorization"], allow_credentials=False,
        ) if low_stock_enabled else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        policy = self.legacy
        if scope["type"] == "http":
            path = get_route_path(scope)
            if self.context is not None and path == "/api/v1/auth/me":
                policy = self.context
            elif self.low_stock is not None and _is_low_stock_path(path):
                policy = self.low_stock
        await policy(scope, receive, send)
