"""Offline browser-policy acceptance with the real current-user HTTP boundary."""
import asyncio
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.dependencies import get_db
from app.core.config import CorsSettings, get_cors_settings
from app.core.cognito_runtime import build_cognito_runtime
from app.core.cognito_token_verifier import InvalidCredential, VerificationUnavailable
from app.core.cors import ScopedCORSMiddleware
from app.main import create_app
from test_current_user_api import HEADERS, PATH, check, no_network_or_database, setup, signing_key
from test_cognito_runtime import inputs, install_transport, signed_token

ORIGIN = "http://localhost:5173"


@pytest.fixture(autouse=True)
def isolate_cors_environment(monkeypatch):
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    monkeypatch.delenv("CORS_AUTH_CONTEXT_ENABLED", raising=False)
    get_cors_settings.cache_clear()
    yield
    get_cors_settings.cache_clear()


def settings(enabled=True, origins=(ORIGIN,)):
    return CorsSettings(_env_file=None, cors_allowed_origins=list(origins),
                        cors_auth_context_enabled=enabled)


def application(context=None, *, enabled=True, origins=(ORIGIN,)):
    return create_app(settings(enabled, origins),
        auth_runtime=context.runtime if context else None,
        auth_session_factory=context.factory if context else None)


def preflight(client, path=PATH, *, origin=ORIGIN, method="GET", headers="Authorization"):
    return client.options(path, headers={"Origin": origin,
        "Access-Control-Request-Method": method, "Access-Control-Request-Headers": headers})


def allowed(response):
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "origin" in response.headers["vary"].lower().split(", ")
    assert "access-control-allow-credentials" not in response.headers
    assert "access-control-expose-headers" not in response.headers


@pytest.mark.parametrize("enabled", [None, False])
def test_default_and_disabled_preserve_legacy_policy(enabled):
    configured = (CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN])
                  if enabled is None else settings(enabled))
    assert configured.cors_auth_context_enabled is False
    with TestClient(create_app(configured)) as client:
        assert preflight(client).status_code == 400
        response = preflight(client, method="POST", headers="Content-Type")
    assert response.status_code == 200
    assert set(response.headers["access-control-allow-methods"].split(", ")) == {
        "GET", "POST", "PATCH", "DELETE"}
    assert "authorization" not in response.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("enabled", [False, True])
def test_empty_origins_still_deny(enabled):
    with TestClient(application(enabled=enabled, origins=())) as client:
        response = preflight(client)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("headers", ["Authorization", "authorization", "AUTHORIZATION",
    "Content-Type, Authorization", "authorization, content-type", "CoNtEnT-TyPe"])
def test_enabled_preflight_is_get_only_and_skips_all_dependencies(setup, headers):
    app = application(setup)
    forbidden = Mock(side_effect=AssertionError("preflight dependency executed"))
    app.dependency_overrides[get_db] = forbidden
    with TestClient(app) as client:
        response = preflight(client, headers=headers)
    assert response.status_code == 200
    allowed(response)
    assert response.headers["access-control-allow-methods"] == "GET"
    assert {"authorization", "content-type"} <= {
        item.strip().lower() for item in response.headers["access-control-allow-headers"].split(",")}
    setup.runtime.verify.assert_not_called()
    forbidden.assert_not_called()
    assert not setup.events and not setup.sessions


@pytest.mark.parametrize("method,headers", [("POST", "Content-Type"),
    ("PATCH", "Authorization"), ("DELETE", "Authorization"), ("HEAD", "Authorization"),
    ("PUT", "Authorization"), ("get", "Authorization"),
    ("GET", "Authorization, X-Private"), ("GET", "X-Private")])
def test_enabled_rejects_unsupported_preflight_without_legacy_fallback(setup, method, headers):
    with TestClient(application(setup)) as client:
        response = preflight(client, method=method, headers=headers)
    assert response.status_code == 400
    allowed(response)
    assert response.headers["access-control-allow-methods"] == "GET"
    assert not setup.events


@pytest.mark.parametrize("origin", ["null", "https://localhost:5173", "http://localhost:5174",
    "http://127.0.0.1:5173", "http://localhost:5173.evil.test", "https://untrusted.example"])
def test_origin_exact_match_does_not_authorize_actual_requests(setup, origin):
    with TestClient(application(setup)) as client:
        denied = preflight(client, origin=origin)
        actual = client.get(PATH, headers={**HEADERS, "Origin": origin})
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers
    check(actual, 200)
    assert "access-control-allow-origin" not in actual.headers
    assert len(setup.sessions) == 1


@pytest.mark.parametrize("path", ["/api/v1/restaurants", "/api/v1/orders", "/health",
    PATH + "/", PATH + "/child", PATH + "other", "/api/v1/auth/ME", "/api/v1/auth//me"])
def test_other_paths_keep_legacy_policy(path):
    with TestClient(application()) as client:
        denied = preflight(client, path)
        compatible = preflight(client, path, method="POST", headers="Content-Type")
    assert denied.status_code == 400
    assert compatible.status_code == 200
    assert "authorization" not in compatible.headers["access-control-allow-headers"].lower()


def test_environment_boolean_and_cached_app_isolation(monkeypatch):
    assert CorsSettings(_env_file=None).cors_auth_context_enabled is False
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", '["http://localhost:5173"]')
    monkeypatch.setenv("CORS_AUTH_CONTEXT_ENABLED", "true")
    assert CorsSettings(_env_file=None).cors_auth_context_enabled is True
    enabled = create_app()
    monkeypatch.setenv("CORS_AUTH_CONTEXT_ENABLED", "false")
    assert CorsSettings(_env_file=None).cors_auth_context_enabled is False
    assert get_cors_settings().cors_auth_context_enabled is True
    get_cors_settings.cache_clear()
    disabled = create_app()
    explicit = create_app(settings(True, ()))
    for app, expected in [(enabled, 200), (disabled, 400), (explicit, 400), (enabled, 200)]:
        with TestClient(app) as client:
            assert preflight(client).status_code == expected


@pytest.mark.parametrize("mode,status", [("success", 200), ("missing", 401),
    ("invalid", 401), ("denied", 403), ("input", 422), ("unexpected", 500),
    ("unavailable", 503), ("unconfigured", 503)])
@pytest.mark.parametrize("with_origin", [False, True])
def test_actual_responses_preserve_auth_contract(setup, mode, status, with_origin):
    if mode in {"invalid", "unexpected", "unavailable"}:
        setup.runtime.verify.side_effect = {
            "invalid": InvalidCredential(), "unexpected": RuntimeError("private"),
            "unavailable": VerificationUnavailable()}[mode]
    if mode == "denied":
        setup.rows[0] = dict(setup.rows[0], state="disabled")
    headers = {} if mode == "missing" else dict(HEADERS)
    if with_origin:
        headers["Origin"] = ORIGIN
    app = application(None if mode == "unconfigured" else setup)
    with TestClient(app) as client:
        response = client.get(PATH + ("?private=x" if mode == "input" else ""), headers=headers)
    check(response, status)
    if with_origin:
        allowed(response)
    else:
        assert "access-control-allow-origin" not in response.headers
        assert "access-control-allow-credentials" not in response.headers
        assert "access-control-expose-headers" not in response.headers
        # Framework releases may add Vary: Origin even without request Origin.
        # The contract is unchanged legacy behavior, not absence of that header.
        baseline_app = application(None if mode == "unconfigured" else setup, enabled=False)
        with TestClient(baseline_app) as client:
            baseline = client.get(PATH + ("?private=x" if mode == "input" else ""), headers=headers)
        assert response.status_code == baseline.status_code
        assert response.content == baseline.content
        assert response.headers == baseline.headers
    if mode in {"success", "denied", "input"}:
        assert len(setup.sessions) == (1 if with_origin else 2)
        for session in setup.sessions:
            session.close.assert_called_once()
    else:
        assert not setup.sessions


@pytest.mark.parametrize("mode,status", [("missing", 401), ("denied", 403), ("valid", 422)])
def test_cors_preserves_input_precedence(setup, mode, status):
    if mode == "denied":
        setup.rows[0] = dict(setup.rows[0], state="disabled")
    headers = {"Origin": ORIGIN, **({} if mode == "missing" else HEADERS)}
    with TestClient(application(setup)) as client:
        response = client.request("GET", PATH + "?private=x", headers=headers, content=b"private")
    check(response, status)
    allowed(response)
    assert bool(setup.sessions) == (mode != "missing")


def test_real_rs256_runtime_and_resolver_with_cors(setup, monkeypatch, signing_key):
    seen, _, _ = install_transport(monkeypatch, signing_key)
    runtime = build_cognito_runtime(**inputs())
    app = create_app(settings(), auth_runtime=runtime, auth_session_factory=setup.factory)
    with TestClient(app) as client:
        assert preflight(client).status_code == 200
        assert not seen and not setup.sessions
        token = signed_token(signing_key)
        response = client.get(PATH, headers={"Origin": ORIGIN, "Authorization": "Bearer " + token})
    check(response, 200)
    allowed(response)
    assert len(seen) == len(setup.sessions) == 1


@pytest.mark.parametrize("path,status", [(PATH, 200), (PATH + "?private=x", 422),
    ("/api/v1/auth%2Fme", 200), ("/api/v1/auth%252Fme", 200)])
def test_decoded_routing_path_and_queries(setup, path, status):
    with TestClient(application(setup)) as client:
        response = preflight(client, path)
        actual = client.get(path, headers={**HEADERS, "Origin": ORIGIN})
    # Installed TestClient unquotes the decoded URL path once more; actual
    # routing and CORS must agree on the resulting scope for both spellings.
    assert response.status_code == 200
    check(actual, status)


@pytest.mark.parametrize("mount", [False, True])
def test_root_path_and_mount_follow_router(setup, mount):
    child = application(setup)
    if mount:
        app = FastAPI()
        app.mount("/gateway", child)
        path, options = "/gateway" + PATH, {}
    else:
        app, path, options = child, "/gateway" + PATH, {"root_path": "/gateway"}
    with TestClient(app, **options) as client:
        assert preflight(client, path).status_code == 200
        response = client.get(path, headers={**HEADERS, "Origin": ORIGIN})
        check(response, 200)
        allowed(response)


def test_near_root_prefix_is_not_a_path_segment(setup):
    with TestClient(application(setup), root_path="/gateway") as client:
        path = "/gateway-other" + PATH
        assert preflight(client, path).status_code == 400
        assert client.get(path, headers=HEADERS).status_code == 404
    assert not setup.events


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
                                   auth_context_enabled=True)(scope, receive, send)
        assert sent == [{"type": "synthetic.reply"}]

    asyncio.run(run())
    assert seen == [scope]



def test_flag_dotenv_environment_precedence_and_invalid_values(tmp_path, monkeypatch):
    dotenv = tmp_path / "synthetic.env"
    dotenv.write_text("CORS_AUTH_CONTEXT_ENABLED=true\nCORS_ALLOWED_ORIGINS=[]\n")
    assert CorsSettings(_env_file=dotenv).cors_auth_context_enabled is True
    monkeypatch.setenv("CORS_AUTH_CONTEXT_ENABLED", "false")
    assert CorsSettings(_env_file=dotenv).cors_auth_context_enabled is False
    monkeypatch.setenv("CORS_AUTH_CONTEXT_ENABLED", "arbitrary-truthy-value")
    with pytest.raises(ValidationError):
        CorsSettings(_env_file=dotenv)


@pytest.mark.parametrize("path,status", [(PATH, 200), ("/api/v1/auth%2Fme", 400)])
def test_asgi_path_is_used_without_extra_decoding(setup, path, status):
    # TestClient additionally unquotes URL paths; use explicit server scopes to
    # distinguish a decoded slash from a literal percent escape in scope.path.
    async def run():
        app = application(setup)
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": "OPTIONS", "scheme": "http", "path": path,
            "raw_path": b"/api/v1/auth%252Fme", "root_path": "", "query_string": b"",
            "headers": [(b"origin", ORIGIN.encode()),
                (b"access-control-request-method", b"GET"),
                (b"access-control-request-headers", b"authorization")],
            "server": ("synthetic", 80), "client": ("synthetic", 123)}
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        await app(scope, receive, send)
        assert sent[0]["status"] == status
        scope["method"] = "GET"
        scope["headers"].append((b"authorization", b"Bearer synthetic-token"))
        sent.clear()
        await app(scope, receive, send)
        assert sent[0]["status"] == (200 if status == 200 else 404)

    asyncio.run(run())
