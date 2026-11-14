"""Restricted API composition for the local two-restaurant Square Sandbox demo."""

from fastapi import FastAPI

from app.api.auth import create_auth_router
from app.api.inventory_low_stock import create_inventory_low_stock_router
from app.api.inventory_movement_history import create_inventory_movement_history_router
from app.api.square_demo import PREVIEW_PATH, create_square_demo_router
from app.core.cognito_runtime_config import load_cognito_runtime
from app.core.config import get_cors_settings
from app.core.cors import ScopedCORSMiddleware
from app.core.square_demo_config import load_square_demo_connections


def create_square_demo_app(
    *, config_path, square_config_path, auth_session_factory, monotonic_clock, wall_clock
) -> FastAPI:
    connections = load_square_demo_connections(square_config_path)
    runtime = load_cognito_runtime(
        config_path, monotonic_clock=monotonic_clock, wall_clock=wall_clock,
    )
    settings = get_cors_settings()
    origins = [str(origin).rstrip("/") for origin in settings.cors_allowed_origins]
    if any(origin.host not in {"127.0.0.1", "localhost", "[::1]"}
           for origin in settings.cors_allowed_origins):
        raise ValueError("Square Sandbox demo requires loopback frontend origins.")
    app = FastAPI(title="RestroPilot Square Sandbox Demo", version="0.1.0")
    app.add_middleware(
        ScopedCORSMiddleware, allow_origins=origins,
        auth_context_enabled=settings.cors_auth_context_enabled,
        low_stock_enabled=settings.cors_low_stock_enabled,
        movement_history_enabled=settings.cors_movement_history_enabled,
        square_preview_path=PREVIEW_PATH,
    )
    auth = {"auth_runtime": runtime, "auth_session_factory": auth_session_factory}
    app.include_router(create_auth_router(**auth))
    app.include_router(create_inventory_low_stock_router(**auth))
    app.include_router(create_inventory_movement_history_router(**auth))
    app.include_router(create_square_demo_router(**auth, connections=connections))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app
