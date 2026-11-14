"""Fresh-process, offline acceptance tests for the explicit development launcher."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


BACKEND = Path(__file__).resolve().parents[1]
SECRET = "private-launcher-secret"
SELECTED = f"postgresql+psycopg://synthetic:{SECRET}@127.0.0.1:55432/selected"

# Keep launcher imports, settings caches, and environment changes out of pytest.
CHILD = r"""
import builtins
import json
import os
from pathlib import Path
import socket
import sys
import types
from datetime import datetime, timezone
import app.dev_auth as launcher
assert not any(name in sys.modules for name in (
    "app.core.config", "app.core.database", "app.main", "sqlalchemy", "dotenv", "uvicorn"))
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
import uvicorn

scenario, auth_path, database_path, *square_paths = sys.argv[1:]
served = []
disposed = []
factory_calls = []
io_attempts = []
server_assertions = []
original_socket = socket.socket
class OfflineSocket(original_socket):
    def __init__(self, family=socket.AF_INET, *args, **kwargs):
        if family in (socket.AF_INET, socket.AF_INET6):
            io_attempts.append("network")
            raise AssertionError("network forbidden")
        super().__init__(family, *args, **kwargs)
socket.socket = OfflineSocket

def forbidden(*args, **kwargs):
    io_attempts.append("database or provider")
    raise AssertionError("external I/O forbidden")
Engine.connect = forbidden
Engine.raw_connection = forbidden
Session.__init__ = forbidden
original_dispose = Engine.dispose
def dispose(self, *args, **kwargs):
    disposed.append(self)
    if scenario.startswith("cleanup_"):
        raise RuntimeError("private-launcher-secret /private/profile.json")
    return original_dispose(self, *args, **kwargs)
Engine.dispose = dispose

# Intercept the actual composition factory while retaining its implementation.
original_import = builtins.__import__
def observe_import(name, *args, **kwargs):
    result = original_import(name, *args, **kwargs)
    module = sys.modules.get("app.main")
    if module is not None and hasattr(module, "create_app_from_auth_config"):
        factory = module.create_app_from_auth_config
        if not getattr(factory, "observed", False):
            def observed(**supplied):
                from app.core.database import SessionLocal, engine
                assert supplied["auth_session_factory"] is SessionLocal
                assert SessionLocal.kw["bind"] is engine
                assert callable(supplied["monotonic_clock"])
                assert isinstance(supplied["monotonic_clock"](), (int, float))
                now = supplied["wall_clock"]()
                assert isinstance(now, datetime) and now.utcoffset() == timezone.utc.utcoffset(now)
                factory_calls.append(supplied)
                if scenario == "construction_error":
                    raise RuntimeError("private-launcher-secret /private/profile.json")
                return factory(**supplied)
            observed.observed = True
            module.create_app_from_auth_config = observed
    return result
builtins.__import__ = observe_import

def serve(application, **kwargs):
    served.append(application)
    import app.main
    from app.core.database import engine
    from app.core.config import get_settings
    from fastapi.testclient import TestClient
    from sqlalchemy.engine import make_url
    assert application is not app.main.app
    assert kwargs == dict(host="127.0.0.1", port=8123, workers=1, reload=False,
                          access_log=False, proxy_headers=False)
    expected = make_url(Path(database_path).read_text().splitlines()[0].split("=", 1)[1])
    assert engine.url == expected
    assert make_url(get_settings().database_url) == expected
    assert make_url(os.environ["DATABASE_URL"]) == expected
    assert "UNRELATED_FILE_VALUE" not in os.environ
    assert "SSLKEYLOGFILE" not in os.environ
    if scenario in ("server_error", "cleanup_server_error"):
        raise RuntimeError("private-launcher-secret /private/profile.json")
    if scenario in ("interrupt", "cleanup_interrupt"):
        raise KeyboardInterrupt
    with TestClient(application) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer abc"}).status_code == 401
        endpoint = "/api/v1/pos/square-sandbox/preview?date=2026-11-14"
        if scenario == "square":
            assert client.get(endpoint).status_code == 401
            assert client.get("/api/v1/restaurants").status_code == 404
        else:
            assert client.get(endpoint).status_code == 404
def checked_serve(*args, **kwargs):
    try:
        return serve(*args, **kwargs)
    except AssertionError as error:
        server_assertions.append(str(error) or "server composition assertion failed")
        raise
uvicorn.run = checked_serve

import app.dev_auth as launcher
assert "app.core.config" not in sys.modules
assert "app.core.database" not in sys.modules
assert "app.main" not in sys.modules
before_environment = dict(os.environ)
before_database = os.environ.get("DATABASE_URL")
if scenario.startswith("initialized:"):
    module_name = scenario.split(":", 1)[1]
    sentinel = types.ModuleType(module_name)
    sys.modules[module_name] = sentinel

arguments = ["--auth-config", auth_path, "--database-env", database_path, "--port", "8123"]
if square_paths:
    arguments += ["--square-sandbox-config", square_paths[0]]
if scenario == "invalid_arguments":
    arguments += ["--unknown-private-launcher-secret"]
if scenario == "invalid_port":
    arguments[-1] = "private-launcher-secret"
if scenario == "no_arguments":
    arguments = []
if scenario == "help":
    arguments = ["--help"]
try:
    status = launcher.main(arguments)
except SystemExit as exc:
    assert scenario == "help" and exc.code == 0
    status = 0
if scenario.startswith("initialized:"):
    assert sys.modules[module_name] is sentinel
    assert os.environ.get("DATABASE_URL") == before_database
if scenario in ("override", "database_alias"):
    assert dict(os.environ) == before_environment
assert not io_attempts, io_attempts
assert not server_assertions, server_assertions
print(json.dumps(dict(status=status, served=len(served), disposed=len(disposed),
                      factories=len(factory_calls))))
"""


@pytest.fixture
def inputs(tmp_path):
    profile = {
        "profile": {"region": "us-east-1", "user_pool_id": "us-east-1_Synthetic", "issuer_type": "original"},
        "token_policy": {"issuer": "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_Synthetic",
                         "interactive_client_ids": ["synthetic-client"], "audience_mode": "ordinary",
                         "resource_audience": None, "required_scopes": [], "leeway": 0},
        "limits": dict(connect_timeout=1, read_timeout=2, total_timeout=3, cache_ttl=20,
                       refresh_cooldown=4, failure_backoff=6, absence_window=2,
                       wait_timeout=0.1, max_waiters=1, max_response_bytes=8192,
                       max_keys=4, max_rsa_bits=4096),
    }
    auth = tmp_path / "profile.json"
    auth.write_text(json.dumps(profile), encoding="utf-8")
    database = tmp_path / "connection.env"
    database.write_text(f"DATABASE_URL={SELECTED}\nUNRELATED_FILE_VALUE=must-not-export\n", encoding="utf-8")
    return auth, database


def invoke(inputs, scenario="success", **environment):
    env = os.environ.copy()
    for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS", "UNRELATED_FILE_VALUE"):
        env.pop(key, None)
    for key in list(env):
        if key != "DATABASE_URL" and key.casefold() == "database_url":
            env.pop(key)
    env.update(DATABASE_URL="postgresql+psycopg://ambient:ignored@127.0.0.1:59999/ambient",
               SSLKEYLOGFILE="/private/unused-key-log", **environment)
    result = subprocess.run([sys.executable, "-B", "-c", CHILD, scenario, *map(str, inputs)],
                            cwd=BACKEND, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert SECRET not in result.stdout + result.stderr
    assert str(inputs[0]) not in result.stdout + result.stderr
    assert str(inputs[1]) not in result.stdout + result.stderr
    if len(inputs) > 2:
        assert str(inputs[2]) not in result.stdout + result.stderr
    if scenario in ("cleanup_success", "cleanup_server_error"):
        expected_code = ("engine_cleanup_failed" if scenario == "cleanup_success"
                         else "configured_startup_failed")
        assert f"Configured development startup failed ({expected_code})." in result.stderr
        other_code = ("configured_startup_failed" if scenario == "cleanup_success"
                      else "engine_cleanup_failed")
        assert other_code not in result.stderr
    if scenario == "cleanup_interrupt":
        assert "Configured development startup failed" not in result.stderr
    return json.loads(result.stdout.splitlines()[-1])


def test_selected_file_bootstraps_real_configured_app_and_disposes_engine(inputs):
    assert invoke(inputs) == dict(status=0, served=1, disposed=1, factories=1)


@pytest.mark.parametrize("scenario,status", [("server_error", 1), ("interrupt", 130),
                                             ("construction_error", 1)])
def test_owned_engine_is_disposed_when_startup_or_server_fails(inputs, scenario, status):
    result = invoke(inputs, scenario)
    assert result == dict(status=status, served=0 if scenario == "construction_error" else 1,
                          disposed=1, factories=1)


@pytest.mark.parametrize("scenario,status", [("cleanup_success", 1),
                                             ("cleanup_server_error", 1),
                                             ("cleanup_interrupt", 130)])
def test_cleanup_error_preserves_prior_startup_failure_or_process_control(inputs, scenario, status):
    assert invoke(inputs, scenario) == dict(status=status, served=1, disposed=1, factories=1)


@pytest.mark.parametrize("name", ["app.main", "app.core.database", "app.core.config"])
def test_initialized_process_is_rejected_without_replacing_state(inputs, name):
    assert invoke(inputs, "initialized:" + name) == dict(status=1, served=0, disposed=0, factories=0)


@pytest.mark.parametrize("name", ["PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"])
def test_libpq_overrides_fail_before_bootstrap(inputs, name):
    assert invoke(inputs, "override", **{name: "private-launcher-secret"}) == dict(
        status=1, served=0, disposed=0, factories=0)


@pytest.mark.parametrize("alias", ["database_url", "Database_Url", "DaTaBaSe_Url"])
@pytest.mark.parametrize("value", ["", "postgresql+psycopg://synthetic:private-launcher-secret@192.0.2.1:5432/remote"])
def test_case_insensitive_database_alias_is_rejected_before_environment_changes(inputs, alias, value):
    # invoke inserts the canonical ambient key before this alias, as in a Linux
    # environment that case-insensitive Settings would otherwise resolve last.
    assert invoke(inputs, "database_alias", **{alias: value}) == dict(
        status=1, served=0, disposed=0, factories=0)


@pytest.mark.parametrize("scenario", ["invalid_arguments", "invalid_port", "no_arguments"])
def test_argument_errors_are_sanitized_and_never_serve(inputs, scenario):
    assert invoke(inputs, scenario) == dict(status=1, served=0, disposed=0, factories=0)


def test_help_uses_native_success_exit_without_loading_configuration(inputs):
    assert invoke(inputs, "help") == dict(status=0, served=0, disposed=0, factories=0)


@pytest.mark.parametrize("body", [
    b"", b"UNRELATED_FILE_VALUE=ignored\n", b"DATABASE_URL=\n", b"\xff",
    b"DATABASE_URL=${DATABASE_URL}\n", b"DATABASE_URL='unterminated\n",
    b"X=" + b"x" * 65536,
])
def test_unusable_selected_file_has_no_ambient_fallback(inputs, body):
    inputs[1].write_bytes(body)
    assert invoke(inputs) == dict(status=1, served=0, disposed=0, factories=0)


@pytest.mark.parametrize("url", [
    "postgresql://u:p@127.0.0.1:5432/db", "postgresql+psycopg://u:p@localhost:5432/db",
    "postgresql+psycopg://u:p@192.0.2.1:5432/db", "postgresql+psycopg://u:p@127.0.0.1/db",
    "postgresql+psycopg://u:p@127.0.0.1:0/db", "postgresql+psycopg://u:p@127.0.0.1:65536/db",
    "postgresql+psycopg://:p@127.0.0.1:5432/db", "postgresql+psycopg://u:@127.0.0.1:5432/db",
    "postgresql+psycopg://u:p@127.0.0.1:5432/", "postgresql+psycopg://u:p@127.0.0.1:5432/db?host=remote",
    "postgresql+psycopg://u:p@127.0.0.1:5432/db?options=-csearch_path=other",
    "postgresql+psycopg://u:%00@127.0.0.1:5432/db",
])
def test_selected_url_must_be_explicit_loopback_postgresql_without_options(inputs, url):
    inputs[1].write_text(f"DATABASE_URL={url}\n", encoding="utf-8")
    assert invoke(inputs) == dict(status=1, served=0, disposed=0, factories=0)


@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize("kind", ["missing", "relative"])
def test_paths_are_required_absolute_existing_files(inputs, which, kind):
    paths = list(inputs)
    paths[which] = paths[which].with_name("private-launcher-secret-missing") if kind == "missing" else Path("private-launcher-secret-relative")
    result = invoke(paths)
    assert result["status"] == 1 and result["served"] == 0


def test_invalid_auth_json_never_serves_and_disposes_owned_engine(inputs):
    inputs[0].write_text('{"private-launcher-secret": invalid}', encoding="utf-8")
    assert invoke(inputs) == dict(status=1, served=0, disposed=1, factories=1)


def test_square_file_selects_restricted_demo_without_contacting_services(inputs, tmp_path):
    square = tmp_path / "square.json"
    square.write_text(json.dumps([{
        "restaurant_id": 2, "location_id": "SyntheticLocation",
        "access_token": SECRET, "timezone": "UTC", "currency": "USD",
    }]), encoding="utf-8")
    square.chmod(0o600)
    opts = dict(CORS_ALLOWED_ORIGINS='["http://127.0.0.1:5173"]')
    assert invoke((*inputs, square), "square", **opts) == dict(
        status=0, served=1, disposed=1, factories=0,
    )
    square.chmod(0o644)
    assert invoke((*inputs, square), "square", **opts) == dict(
        status=1, served=0, disposed=1, factories=0,
    )
