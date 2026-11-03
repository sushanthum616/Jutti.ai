"""Offline low-stock browser policy checks; no resource authorization claims."""
import asyncio
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.responses import JSONResponse

from app.api.dependencies import get_db
from app.core.config import CorsSettings, get_cors_settings
from app.core.cors import ScopedCORSMiddleware
from app.main import create_app
from test_current_user_api import no_network_or_database

ORIGIN = "http://localhost:5173"
PATH = "/api/v1/restaurants/1/inventory/low-stock"
ME = "/api/v1/auth/me"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    for key in ["CORS_ALLOWED_ORIGINS", "CORS_AUTH_CONTEXT_ENABLED", "CORS_LOW_STOCK_ENABLED"]:
        monkeypatch.delenv(key, raising=False)
    get_cors_settings.cache_clear()
    yield
    get_cors_settings.cache_clear()


def settings(low_stock=True, auth=False, origins=(ORIGIN,)):
    return CorsSettings(_env_file=None, cors_allowed_origins=list(origins),
                        cors_low_stock_enabled=low_stock, cors_auth_context_enabled=auth)


def preflight(client, path=PATH, *, origin=ORIGIN, method="GET", headers="Authorization"):
    return client.options(path, headers={"Origin": origin,
        "Access-Control-Request-Method": method, "Access-Control-Request-Headers": headers})


def allowed(response):
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "origin" in response.headers["vary"].lower()
    assert "access-control-allow-credentials" not in response.headers
    assert "access-control-expose-headers" not in response.headers


@pytest.mark.parametrize("enabled", [None, False])
def test_default_and_disabled_are_legacy_policy(enabled):
    configured = (CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN])
                  if enabled is None else settings(low_stock=enabled))
    assert configured.cors_low_stock_enabled is False
    with TestClient(create_app(configured)) as client:
        assert preflight(client).status_code == 400
        response = preflight(client, method="POST", headers="Content-Type")
    assert response.status_code == 200
    assert set(response.headers["access-control-allow-methods"].split(", ")) == {
        "GET", "POST", "PATCH", "DELETE"}
    assert "authorization" not in response.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("low_stock,auth", [(False, False), (False, True), (True, False), (True, True)])
def test_main_wires_independent_flags_and_preserves_other_routes(low_stock, auth):
    with TestClient(create_app(settings(low_stock=low_stock, auth=auth))) as client:
        assert preflight(client).status_code == (200 if low_stock else 400)
        assert preflight(client, ME).status_code == (200 if auth else 400)
        for path in ["/health", "/api/v1/restaurants/1/inventory", "/api/v1/orders"]:
            assert preflight(client, path).status_code == 400
            assert preflight(client, path, method="POST", headers="Content-Type").status_code == 200


@pytest.mark.parametrize("headers", ["Authorization", "authorization", "AUTHORIZATION",
    "Content-Type, Authorization", "authorization, content-type", "Accept, Accept-Language, Authorization",
    "Content-Language, Content-Type", "CoNtEnT-TyPe"])
def test_enabled_preflight_skips_verifier_factory_report_and_database(monkeypatch, headers):
    import app.api.inventory_low_stock as endpoint
    forbidden = Mock(side_effect=AssertionError("preflight must not invoke application dependencies"))
    runtime = Mock()
    runtime.verify = forbidden
    monkeypatch.setattr(endpoint, "get_inventory_low_stock", forbidden)
    app = create_app(settings(), auth_runtime=runtime, auth_session_factory=forbidden)
    app.dependency_overrides[get_db] = forbidden
    with TestClient(app) as client:
        response = preflight(client, headers=headers)
    assert response.status_code == 200
    allowed(response)
    assert response.headers["access-control-allow-methods"] == "GET"
    assert {"authorization", "content-type"} <= {
        item.strip().lower() for item in response.headers["access-control-allow-headers"].split(",")}
    forbidden.assert_not_called()


@pytest.mark.parametrize("method,headers", [("POST", "Content-Type"), ("PATCH", "Authorization"),
    ("DELETE", "Authorization"), ("HEAD", "Authorization"), ("PUT", "Authorization"),
    ("get", "Authorization"), ("GET", "Authorization, X-Private"), ("GET", "X-Private")])
def test_scoped_denials_do_not_fall_back_to_legacy(method, headers):
    with TestClient(create_app(settings())) as client:
        response = preflight(client, method=method, headers=headers)
    assert response.status_code == 400
    allowed(response)
    assert response.headers["access-control-allow-methods"] == "GET"


@pytest.mark.parametrize("origin", ["null", "https://localhost:5173", "http://localhost:5174",
    "http://127.0.0.1:5173", "http://localhost:5173.evil.test", "https://untrusted.example"])
def test_origins_match_exactly(origin):
    with TestClient(create_app(settings())) as client:
        response = preflight(client, origin=origin)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("low_stock", [False, True])
def test_empty_origins_deny_preflight(low_stock):
    with TestClient(create_app(settings(low_stock=low_stock, origins=()))) as client:
        response = preflight(client)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("identifier", ["1", "2147483647", "01", "+1", "1.0", "%201%20", "%2B1", "%31"])
def test_coercible_and_encoded_route_identifiers(identifier):
    with TestClient(create_app(settings())) as client:
        response = preflight(client, PATH.replace("/1/", f"/{identifier}/") + "?role=owner")
    assert response.status_code == 200
    assert response.headers["access-control-allow-methods"] == "GET"


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "9" * 5000,
    "word", "1.5", "true", "1e0", "", "1%2F2"])
def test_invalid_identifiers_keep_legacy_policy(identifier):
    with TestClient(create_app(settings())) as client:
        path = PATH.replace("/1/", f"/{identifier}/")
        assert preflight(client, path).status_code == 400
        assert preflight(client, path, method="POST", headers="Content-Type").status_code == 200


@pytest.mark.parametrize("path", [PATH + "/", PATH + "/child", PATH + "other",
    PATH.replace("low-stock", "LOW-STOCK"), PATH.replace("/inventory/", "//inventory/"),
    PATH.replace("/restaurants/", "/restaurant/"), "/prefix" + PATH,
    "/api/v1/restaurants/1/inventory", "/api/v1/restaurants/1/inventory/low-stock-more"])
def test_path_variants_keep_legacy_policy(path):
    with TestClient(create_app(settings())) as client:
        assert preflight(client, path).status_code == 400
        response = preflight(client, path, method="POST", headers="Content-Type")
    assert response.status_code == 200
    assert "authorization" not in response.headers["access-control-allow-headers"].lower()


def controlled_app(status, *, enabled=True):
    async def downstream(scope, receive, send):
        if scope["type"] == "lifespan":
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif message["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        headers = {"Cache-Control": "no-store", "X-Synthetic": "preserved"}
        if status == 401:
            headers["WWW-Authenticate"] = "Bearer"
        await JSONResponse({"synthetic_status": status}, status_code=status,
                           headers=headers)(scope, receive, send)
    return ScopedCORSMiddleware(downstream, allow_origins=[ORIGIN], low_stock_enabled=enabled)


@pytest.mark.parametrize("status", [200, 401, 403, 404, 422, 500, 503])
@pytest.mark.parametrize("origin", [ORIGIN, None, "https://untrusted.example"])
def test_actual_response_status_body_cache_challenge_preserved(status, origin):
    headers = {"Authorization": "Bearer synthetic"}
    if origin is not None:
        headers["Origin"] = origin
    with TestClient(controlled_app(status)) as client:
        response = client.get(PATH, headers=headers)
    assert response.status_code == status
    assert response.json() == {"synthetic_status": status}
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-synthetic"] == "preserved"
    assert response.headers.get("www-authenticate") == ("Bearer" if status == 401 else None)
    if origin == ORIGIN:
        allowed(response)
    else:
        assert "access-control-allow-origin" not in response.headers
        assert "access-control-allow-credentials" not in response.headers
        assert "access-control-expose-headers" not in response.headers
        with TestClient(controlled_app(status, enabled=False)) as client:
            baseline = client.get(PATH, headers=headers)
        assert (response.status_code, response.content, response.headers) == (
            baseline.status_code, baseline.content, baseline.headers)


@pytest.mark.parametrize("mount", [False, True])
def test_effective_route_path_handles_mounts_and_root_path(mount):
    child = create_app(settings())
    if mount:
        app = FastAPI()
        app.mount("/gateway", child)
        options = {}
    else:
        app, options = child, {"root_path": "/gateway"}
    with TestClient(app, **options) as client:
        response = preflight(client, "/gateway" + PATH)
    assert response.status_code == 200
    assert response.headers["access-control-allow-methods"] == "GET"


def test_near_root_prefix_is_not_a_path_segment():
    with TestClient(create_app(settings()), root_path="/gateway") as client:
        path = "/gateway-other" + PATH
        assert preflight(client, path).status_code == 400
        assert preflight(client, path, method="POST", headers="Content-Type").status_code == 200


@pytest.mark.parametrize("path,status", [(PATH, 200),
    (PATH.replace("/1/", "/+1/"), 200), (PATH.replace("/1/", "/ 1 /"), 200),
    (PATH.replace("/1/", "/%31/"), 400),
    (PATH.replace("/inventory/", "%2Finventory/"), 400)])
def test_raw_asgi_scope_path_is_not_unquoted_again(path, status):
    async def run():
        app = create_app(settings())
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": "OPTIONS", "scheme": "http", "path": path,
            "raw_path": b"/deliberately-different", "root_path": "", "query_string": b"",
            "headers": [(b"origin", ORIGIN.encode()), (b"access-control-request-method", b"GET"),
                        (b"access-control-request-headers", b"authorization")],
            "server": ("synthetic", 80), "client": ("synthetic", 123)}
        sent = []

        async def receive():
            pytest.fail("Preflight must not read a body")

        async def send(message):
            sent.append(message)

        await app(scope, receive, send)
        assert sent[0]["status"] == status
    asyncio.run(run())


def test_environment_cache_and_explicit_settings_isolate_apps(monkeypatch):
    assert CorsSettings(_env_file=None).cors_low_stock_enabled is False
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", '["http://localhost:5173"]')
    monkeypatch.setenv("CORS_LOW_STOCK_ENABLED", "true")
    assert CorsSettings(_env_file=None).cors_low_stock_enabled is True
    enabled = create_app()
    monkeypatch.setenv("CORS_LOW_STOCK_ENABLED", "false")
    assert CorsSettings(_env_file=None).cors_low_stock_enabled is False
    assert get_cors_settings().cors_low_stock_enabled is True
    get_cors_settings.cache_clear()
    disabled = create_app()
    explicit = create_app(settings(origins=()))
    for app, expected in [(enabled, 200), (disabled, 400), (explicit, 400), (enabled, 200)]:
        with TestClient(app) as client:
            assert preflight(client).status_code == expected


def test_dotenv_environment_precedence_and_invalid_boolean(tmp_path, monkeypatch):
    dotenv = tmp_path / "synthetic.env"
    dotenv.write_text("CORS_LOW_STOCK_ENABLED=true\nCORS_ALLOWED_ORIGINS=[]\n")
    assert CorsSettings(_env_file=dotenv).cors_low_stock_enabled is True
    monkeypatch.setenv("CORS_LOW_STOCK_ENABLED", "false")
    assert CorsSettings(_env_file=dotenv).cors_low_stock_enabled is False
    monkeypatch.setenv("CORS_LOW_STOCK_ENABLED", "arbitrary-truthy-value")
    with pytest.raises(ValidationError):
        CorsSettings(_env_file=dotenv)


@pytest.mark.parametrize("scope_type", ["lifespan", "websocket"])
def test_non_http_scopes_pass_through(scope_type):
    scope, seen = {"type": scope_type}, []

    async def downstream(actual_scope, receive, send):
        seen.append(actual_scope)
        assert await receive() == {"type": "synthetic"}
        await send({"type": "synthetic.reply"})

    async def run():
        sent = []

        async def receive():
            return {"type": "synthetic"}

        async def send(message):
            sent.append(message)

        await ScopedCORSMiddleware(downstream, allow_origins=[ORIGIN],
            auth_context_enabled=True, low_stock_enabled=True)(scope, receive, send)
        assert sent == [{"type": "synthetic.reply"}]

    asyncio.run(run())
    assert seen == [scope]
