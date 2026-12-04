"""Default app exposure: no provider/store access for excluded operations."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from fastapi.routing import iter_route_contexts

import app.main as module
from app.api.dependencies import get_db
from app.core.config import CorsSettings
from test_cognito_app_composition import arguments
from test_cognito_runtime_config import save
from test_current_user_api import IDENTITY, no_network_or_database

READS = {
    "/health",
    "/api/v1/auth/me",
    "/api/v1/onboarding/restaurant-verification",
    "/api/v1/restaurants/{restaurant_id}/orders/saved",
    "/api/v1/restaurants/{restaurant_id}/sales/saved-summary",
    "/api/v1/restaurants/{restaurant_id}/inventory/low-stock",
    "/api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history",
}
EXCLUDED = [
    ("GET", "/api/v1/restaurants"),
    ("POST", "/api/v1/restaurants"),
    ("POST", "/api/v1/onboarding/restaurant-verification/review"),
    ("POST", "/api/v1/onboarding/restaurant-verification/activate"),
    ("GET", "/api/v1/restaurants/1"),
    ("GET", "/api/v1/restaurants/1/inventory"),
    ("GET", "/api/v1/restaurants/1/ingredients"),
    ("POST", "/api/v1/restaurants/1/ingredients"),
    ("PATCH", "/api/v1/restaurants/1/ingredients/1"),
    ("GET", "/api/v1/restaurants/1/orders"),
    ("POST", "/api/v1/restaurants/1/orders"),
    ("POST", "/api/v1/restaurants/1/orders/1/complete"),
    ("POST", "/api/v1/restaurants/1/orders/1/cancel"),
    ("GET", "/api/v1/restaurants/1/menu-items"),
    ("GET", "/api/v1/restaurants/1/expenses"),
    ("GET", "/api/v1/restaurants/1/dashboard/summary"),
    ("GET", "/api/v1/restaurants/1/inventory/shortage"),
    ("GET", "/api/v1/restaurants/1/inventory/waste-report"),
    ("GET", "/api/v1/restaurants/1/ingredient-consumption"),
    ("POST", "/api/v1/agents/manager"),
    ("GET", "/openapi.json"),
    ("GET", "/docs"),
    ("GET", "/redoc"),
]


@pytest.fixture(params=["module", "default", "configured", "injected"])
def application(request, tmp_path, monkeypatch):
    runtime = Mock()
    runtime.verify.return_value = IDENTITY
    factory = Mock(side_effect=AssertionError("No session for excluded routes"))
    cors = CorsSettings(_env_file=None)
    if request.param == "module":
        app = module.app
    elif request.param == "default":
        app = module.create_app(cors)
    elif request.param == "configured":
        monkeypatch.setattr(module, "load_cognito_runtime", Mock(return_value=runtime))
        app = module.create_app_from_auth_config(
            **arguments(save(tmp_path), factory), cors_settings=cors)
    else:
        app = module.create_app(cors, auth_runtime=runtime, auth_session_factory=factory)
    dependency = Mock(side_effect=AssertionError("Legacy dependency must not run"))
    app.dependency_overrides[get_db] = dependency
    yield app, runtime, factory, dependency
    app.dependency_overrides.pop(get_db, None)


def test_all_default_entry_points_have_exact_read_allowlist(application):
    app, runtime, factory, dependency = application
    assert {(route.path, method) for route in iter_route_contexts(app.routes) for method in route.methods} == {
        (path, "GET") for path in READS} | {
            ("/api/v1/onboarding/restaurant-verification", "POST")}
    assert set(app.openapi()["paths"]) == READS
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        for path in [
            "/api/v1/auth/me",
            "/api/v1/onboarding/restaurant-verification",
            "/api/v1/restaurants/1/orders/saved",
            "/api/v1/restaurants/1/sales/saved-summary",
            "/api/v1/restaurants/1/inventory/low-stock",
            "/api/v1/restaurants/1/ingredients/1/inventory/history",
        ]:
            result = client.get(path)
            assert result.status_code == 401
            assert result.headers["cache-control"] == "no-store"
        for method in ["POST", "PUT", "PATCH", "DELETE"]:
            assert client.request(method, "/api/v1/auth/me").status_code == 405
    runtime.verify.assert_not_called()
    factory.assert_not_called()
    dependency.assert_not_called()


@pytest.mark.parametrize("method,path", EXCLUDED)
@pytest.mark.parametrize("bearer", [False, True])
def test_excluded_operations_never_authenticate_or_open_store(application, method, path, bearer):
    app, runtime, factory, dependency = application
    headers = {"Authorization": "Bearer valid-manager-credential"} if bearer else {}
    with TestClient(app) as client:
        response = client.request(method, path, headers=headers)
    assert response.status_code == 404
    runtime.verify.assert_not_called()
    factory.assert_not_called()
    dependency.assert_not_called()


def test_legacy_compatibility_is_explicit_and_retains_http_schema():
    legacy = module.create_legacy_development_app(CorsSettings(_env_file=None))
    assert legacy is not module.app
    with TestClient(legacy) as client:
        schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert "/api/v1/restaurants" in schema.json()["paths"]
    assert "/api/v1/restaurants" not in module.app.openapi()["paths"]


def test_preflight_does_not_make_excluded_write_route_available():
    app = module.create_app(CorsSettings(
        _env_file=None, cors_allowed_origins=["http://127.0.0.1:5173"]))
    with TestClient(app) as client:
        preflight = client.options("/api/v1/restaurants", headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type"})
        assert preflight.status_code == 200
        assert client.post("/api/v1/restaurants", json={}).status_code == 404
