"""Independent applicant browser policy; preflight never grants access."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import CorsSettings
from app.main import create_app
from test_current_user_api import no_network_or_database

PATH = "/api/v1/onboarding/restaurant-verification"
ORIGIN = "http://localhost:5173"


def application(**flags):
    return create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN], **flags))


def preflight(client, path=PATH, method="POST", headers="authorization,content-type", origin=ORIGIN):
    return client.options(path, headers={"Origin": origin,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": headers})


def test_default_off_and_other_browser_flags_do_not_enable_applicants(monkeypatch):
    monkeypatch.delenv("CORS_RESTAURANT_VERIFICATION_ENABLED", raising=False)
    assert CorsSettings(_env_file=None).cors_restaurant_verification_enabled is False
    with TestClient(application(cors_auth_context_enabled=True, cors_low_stock_enabled=True,
            cors_movement_history_enabled=True, cors_order_reads_enabled=True,
            cors_saved_sales_enabled=True)) as client:
        assert preflight(client).status_code == 400


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_opt_in_allows_exact_methods_without_credentials_or_database(method):
    with TestClient(application(cors_restaurant_verification_enabled=True)) as client:
        result = preflight(client, method=method)
        assert result.status_code == 200
        assert result.headers["access-control-allow-origin"] == ORIGIN
        assert set(result.headers["access-control-allow-methods"].split(", ")) == {"GET", "POST"}
        assert "access-control-allow-credentials" not in result.headers
        actual = client.request(method, PATH, headers={"Origin": ORIGIN})
        assert actual.status_code == 401
        assert actual.headers["access-control-allow-origin"] == ORIGIN
        assert actual.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("path", [PATH + "/", PATH + "/review", PATH + "/activate",
    "/api/v1/auth/me", "/api/v1/restaurants/1/inventory/low-stock",
    "/api/v1/restaurants/1/orders/saved", "/api/v1/restaurants/1/sales/saved-summary"])
def test_applicant_flag_does_not_broaden_other_paths(path):
    with TestClient(application(cors_restaurant_verification_enabled=True)) as client:
        assert preflight(client, path=path).status_code == 400


@pytest.mark.parametrize("method,headers,origin", [
    ("PATCH", "authorization", ORIGIN), ("DELETE", "authorization", ORIGIN),
    ("POST", "authorization,x-reviewer", ORIGIN),
    ("POST", "authorization", "https://untrusted.example"),
])
def test_enabled_policy_rejects_other_methods_headers_and_origins(method, headers, origin):
    with TestClient(application(cors_restaurant_verification_enabled=True)) as client:
        assert preflight(client, method=method, headers=headers, origin=origin).status_code == 400


def test_root_path_uses_routings_effective_path():
    with TestClient(application(cors_restaurant_verification_enabled=True), root_path="/gateway") as client:
        assert preflight(client, path="/gateway" + PATH).status_code == 200
        assert client.get("/gateway" + PATH).status_code == 401
        assert preflight(client, path="/gateway" + PATH + "/review").status_code == 400


def test_process_flag_loads_independently(monkeypatch):
    monkeypatch.setenv("CORS_RESTAURANT_VERIFICATION_ENABLED", "true")
    monkeypatch.setenv("CORS_AUTH_CONTEXT_ENABLED", "false")
    settings = CorsSettings(_env_file=None)
    assert settings.cors_restaurant_verification_enabled is True
    assert settings.cors_auth_context_enabled is False
