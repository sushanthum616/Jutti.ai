from fastapi import FastAPI

from app.api.auth import create_auth_router
from app.api.restaurant_verification import create_restaurant_verification_router
from app.api.daily_sales import router as daily_sales_router
from app.api.dashboard_summary import router as dashboard_summary_router
from app.api.demo_inventory_receipts import router as demo_inventory_receipts_router
from app.api.expenses import router as expenses_router
from app.api.ingredient_consumption import router as ingredient_consumption_router
from app.api.ingredients import router as ingredients_router
from app.api.inventory import router as inventory_router
from app.api.inventory_low_stock import create_inventory_low_stock_router
from app.api.inventory_movement_history import create_inventory_movement_history_router
from app.api.inventory_shortage import router as inventory_shortage_router
from app.api.inventory_waste_report import router as inventory_waste_report_router
from app.api.item_sales import router as item_sales_router
from app.api.menu_items import router as menu_items_router
from app.api.order_items import router as order_items_router
from app.api.orders import router as orders_router
from app.api.recipe_items import router as recipe_items_router
from app.api.restaurants import router as restaurants_router
from app.api.saved_orders import create_saved_orders_router
from app.api.saved_sales import create_saved_sales_router
from app.core.cognito_runtime_config import load_cognito_runtime
from app.core.cognito_token_verifier import TokenPolicyInvalid
from app.core.config import CorsSettings, get_cors_settings
from app.core.cors import ScopedCORSMiddleware


def create_app(cors_settings: CorsSettings | None = None, *,
               auth_runtime=None, auth_session_factory=None) -> FastAPI:
    """Authenticated operational reads plus isolated verification intake."""
    return _create_read_app(cors_settings, auth_runtime=auth_runtime,
                            auth_session_factory=auth_session_factory, docs_enabled=False)


def _create_read_app(cors_settings, *, auth_runtime, auth_session_factory,
                     docs_enabled: bool) -> FastAPI:
    settings = cors_settings if cors_settings is not None else get_cors_settings()
    application = FastAPI(title="RestroPilot API", version="0.1.0",
                          docs_url="/docs" if docs_enabled else None,
                          redoc_url="/redoc" if docs_enabled else None,
                          openapi_url="/openapi.json" if docs_enabled else None)
    application.add_middleware(
        ScopedCORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in settings.cors_allowed_origins],
        auth_context_enabled=settings.cors_auth_context_enabled,
        low_stock_enabled=settings.cors_low_stock_enabled,
        movement_history_enabled=settings.cors_movement_history_enabled,
        order_reads_enabled=settings.cors_order_reads_enabled,
        saved_sales_enabled=settings.cors_saved_sales_enabled,
        restaurant_verification_enabled=settings.cors_restaurant_verification_enabled,
    )
    application.include_router(create_auth_router(
        auth_runtime=auth_runtime, auth_session_factory=auth_session_factory))
    application.include_router(create_inventory_low_stock_router(
        auth_runtime=auth_runtime, auth_session_factory=auth_session_factory))
    application.include_router(create_inventory_movement_history_router(
        auth_runtime=auth_runtime, auth_session_factory=auth_session_factory))

    application.include_router(create_saved_orders_router(
        auth_runtime=auth_runtime, auth_session_factory=auth_session_factory))

    application.include_router(create_saved_sales_router(
        auth_runtime=auth_runtime, auth_session_factory=auth_session_factory))

    application.include_router(create_restaurant_verification_router(
        auth_runtime=auth_runtime, auth_session_factory=auth_session_factory))

    @application.get("/health")
    def health():
        return {"status": "ok"}

    return application


def create_legacy_development_app(
        cors_settings: CorsSettings | None = None, *,
        auth_runtime=None, auth_session_factory=None) -> FastAPI:
    """Explicit compatibility factory with legacy unauthenticated resource routes.

    Intended for controlled local development and legacy regression tests.
    Factory construction does not enforce listener binding or network isolation.
    The normal exported app and configured launcher never select this factory.
    """
    application = _create_read_app(
        cors_settings, auth_runtime=auth_runtime,
        auth_session_factory=auth_session_factory, docs_enabled=True)
    application.include_router(restaurants_router)
    application.include_router(inventory_router)
    application.include_router(inventory_shortage_router)
    application.include_router(inventory_waste_report_router)
    application.include_router(ingredients_router)
    application.include_router(expenses_router)
    application.include_router(menu_items_router)
    application.include_router(recipe_items_router)
    application.include_router(orders_router)
    application.include_router(order_items_router)
    application.include_router(dashboard_summary_router)
    application.include_router(daily_sales_router)  # development-data demo only
    application.include_router(item_sales_router)  # development-data demo only
    application.include_router(demo_inventory_receipts_router)  # development-data demo only
    application.include_router(ingredient_consumption_router)
    return application


def create_app_from_auth_config(*, config_path, auth_session_factory,
                                monotonic_clock, wall_clock,
                                cors_settings: CorsSettings | None = None) -> FastAPI:
    """Assemble one explicitly configured app without probing provider or store.

    The trusted caller selects the local file and owns the Engine/factory. A
    callable factory must return a new dedicated Session for each verified request;
    construction does not invoke it. Assembly alone establishes no live readiness
    or resource authorization. The default app exposes the same read surface
    with authentication unconfigured.
    """
    try:
        if not callable(auth_session_factory):
            raise TokenPolicyInvalid()
        runtime = load_cognito_runtime(
            config_path, monotonic_clock=monotonic_clock, wall_clock=wall_clock)
        return create_app(cors_settings, auth_runtime=runtime,
                          auth_session_factory=auth_session_factory)
    except Exception:
        raise TokenPolicyInvalid() from None


app = create_app()
