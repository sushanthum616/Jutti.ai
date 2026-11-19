"""CORS settings and browser-policy checks; no PostgreSQL connection required."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pydantic_settings.exceptions import SettingsError
from sqlalchemy.exc import SQLAlchemyError

from app.api import restaurants
from app.api.dependencies import get_db
from app.core.config import CorsSettings, get_cors_settings
from app.main import create_legacy_development_app
from app.services.restaurants import RestaurantInUseError

ALLOWED_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


@pytest.fixture(autouse=True)
def isolate_cors_environment(monkeypatch):
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    get_cors_settings.cache_clear()
    yield
    get_cors_settings.cache_clear()


def make_app(origins=ALLOWED_ORIGINS):
    return create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=origins))


def test_cors_defaults_to_no_allowed_origins_without_database_settings():
    settings = CorsSettings(_env_file=None)
    assert settings.cors_allowed_origins == []
    with TestClient(create_legacy_development_app(settings)) as client:
        response = client.options("/api/v1/restaurants", headers={
            "Origin": ALLOWED_ORIGINS[0],
            "Access-Control-Request-Method": "POST",
        })
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers
        assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("origin", ALLOWED_ORIGINS)
@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
def test_allowed_preflight_does_not_call_database(origin, method):
    application = make_app()

    def unexpected_database():
        pytest.fail("CORS preflight must not resolve the database dependency")

    application.dependency_overrides[get_db] = unexpected_database
    with TestClient(application) as client:
        response = client.options("/api/v1/restaurants/1", headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert set(response.headers["access-control-allow-methods"].split(", ")) == {"GET", "POST", "PATCH", "DELETE"}
    assert "content-type" in response.headers["access-control-allow-headers"].lower()
    assert "Origin" in response.headers["vary"]
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize("origin", [
    "http://localhost:3000", "https://localhost:5173", "http://localhost:5174",
    "http://localhost:5173.evil.test", "https://untrusted.example", "null",
])
def test_other_origins_are_not_allowed(origin):
    with TestClient(make_app()) as client:
        preflight = client.options("/api/v1/restaurants", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
        })
        response = client.get("/health", headers={"Origin": origin})
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    # CORS controls browser access to responses, not general HTTP authorization.
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(("method", "headers"), [
    ("PUT", "content-type"), ("TRACE", "content-type"),
    ("POST", "authorization"), ("POST", "x-unapproved-header"),
])
def test_preflight_rejects_unconfigured_methods_and_headers(method, headers):
    with TestClient(make_app()) as client:
        response = client.options("/api/v1/restaurants", headers={
            "Origin": ALLOWED_ORIGINS[0], "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        })
    assert response.status_code == 400


def test_allowed_actual_response_and_same_origin_health():
    with TestClient(make_app()) as client:
        allowed = client.get("/health", headers={"Origin": ALLOWED_ORIGINS[0]})
        no_origin = client.get("/health")
    assert allowed.status_code == no_origin.status_code == 200
    assert allowed.json() == no_origin.json() == {"status": "ok"}
    assert allowed.headers["access-control-allow-origin"] == ALLOWED_ORIGINS[0]
    assert "access-control-allow-credentials" not in allowed.headers
    assert "access-control-allow-origin" not in no_origin.headers


@pytest.mark.parametrize(("method", "path", "expected"), [
    ("GET", "/api/v1/restaurants/invalid", 422),
    ("GET", "/api/v1/restaurants/1", 404),
    ("DELETE", "/api/v1/restaurants/1", 409),
    ("GET", "/api/v1/restaurants", 500),
])
def test_handled_api_errors_include_cors_headers(monkeypatch, method, path, expected):
    application = make_app()

    def no_database():
        yield None

    def conflict(*args):
        raise RestaurantInUseError()

    def database_failure(*args):
        raise SQLAlchemyError("simulated database failure")

    application.dependency_overrides[get_db] = no_database
    monkeypatch.setattr(restaurants, "get_restaurant", lambda *args: None)
    monkeypatch.setattr(restaurants, "delete_restaurant", conflict)
    monkeypatch.setattr(restaurants, "list_restaurants", database_failure)
    with TestClient(application) as client:
        response = client.request(method, path, headers={"Origin": ALLOWED_ORIGINS[0]})
    assert response.status_code == expected
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGINS[0]


@pytest.mark.parametrize("origin", [
    "*", "http://*.example.test", "null", "ftp://localhost:5173", "localhost:5173",
    "http://user:placeholder@localhost:5173", "http://localhost:5173/path",
    "http://localhost:5173?query=1", "http://localhost:5173#fragment",
])
def test_settings_reject_wildcards_and_non_origin_urls(origin):
    with pytest.raises(ValidationError):
        CorsSettings(_env_file=None, cors_allowed_origins=[origin])


def test_settings_read_json_array_and_process_environment_takes_precedence(tmp_path, monkeypatch):
    template = tmp_path / "settings.env"
    template.write_text('CORS_ALLOWED_ORIGINS=["http://localhost:5173"]\nPOSTGRES_PASSWORD=unused-placeholder\n')
    dotenv_settings = CorsSettings(_env_file=template)
    assert [str(origin).rstrip("/") for origin in dotenv_settings.cors_allowed_origins] == [ALLOWED_ORIGINS[0]]
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", json.dumps([ALLOWED_ORIGINS[1]]))
    env_settings = CorsSettings(_env_file=template)
    assert [str(origin).rstrip("/") for origin in env_settings.cors_allowed_origins] == [ALLOWED_ORIGINS[1]]


def test_create_app_uses_configured_origins_and_normalizes_trailing_slash(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", '["http://localhost:5173/"]')
    with TestClient(create_legacy_development_app()) as client:
        response = client.get("/health", headers={"Origin": ALLOWED_ORIGINS[0]})
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGINS[0]


def test_malformed_environment_list_fails_configuration(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "not-a-json-array")
    with pytest.raises(SettingsError):
        CorsSettings(_env_file=None)
