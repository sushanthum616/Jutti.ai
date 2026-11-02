"""Exclusive browser policies; neither policy authorizes an HTTP caller."""
from collections.abc import Sequence

from starlette._utils import get_route_path
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send


class ScopedCORSMiddleware:
    """Opt in to Bearer preflight only at the existing account-context path.

    Reuse routing's effective-path calculation, including root_path handling.
    Do not nest policies: a legacy layer must not approve a scoped denial.
    Standard CORS still forwards actual requests; resource authorization is
    independent. Non-HTTP scopes and default/disabled behavior pass unchanged.
    """

    def __init__(self, app: ASGIApp, *, allow_origins: Sequence[str],
                 auth_context_enabled: bool = False):
        self.legacy = CORSMiddleware(
            app, allow_origins=allow_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type"], allow_credentials=False,
        )
        self.context = CORSMiddleware(
            app, allow_origins=allow_origins, allow_methods=["GET"],
            allow_headers=["Content-Type", "Authorization"], allow_credentials=False,
        ) if auth_context_enabled else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        policy = self.legacy
        if (self.context is not None and scope["type"] == "http"
                and get_route_path(scope) == "/api/v1/auth/me"):
            policy = self.context
        await policy(scope, receive, send)
