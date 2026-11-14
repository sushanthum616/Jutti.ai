"""Explicit loopback development startup with configured /me account context.

By default this serves the existing full API with its existing route policies.
With an explicit private Square Sandbox file, serve only the protected demo API.
Run as a new process with explicit local files; pass file paths, not credentials.
"""
import argparse
from datetime import datetime, timezone
from io import StringIO
import os
from pathlib import Path
import sys
import time


_MAX_DATABASE_BYTES = 64 * 1024
_INITIALIZED_MODULES = ("app.core.config", "app.core.database", "app.main")
_DATABASE_OVERRIDES = ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS")
_ERROR_CODES = frozenset({
    "invalid_arguments", "absolute_paths_required", "invalid_database_config",
    "fresh_process_required", "unsafe_database_environment", "configured_startup_failed",
    "engine_cleanup_failed", "startup_failed",
})


class StartupError(Exception):
    """Fixed error category; never settings, selected paths or driver messages."""
    def __init__(self, code):
        self.code = code if type(code) is str and code in _ERROR_CODES else "startup_failed"
        super().__init__(self.code)


def _fail(code):
    raise StartupError(code) from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        _fail("invalid_arguments")


def parse_arguments(argv=None):
    parser = _Parser(description=__doc__)
    parser.add_argument("--auth-config", required=True, type=Path)
    parser.add_argument("--database-env", required=True, type=Path)
    parser.add_argument("--square-sandbox-config", type=Path,
                        help="Serve only the local Square demo API using this private JSON file")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        _fail("invalid_arguments")
    return args


def _absolute_path(value):
    try:
        path = Path(value)
        if not path.is_absolute():
            _fail("absolute_paths_required")
        return path
    except StartupError:
        raise
    except Exception:
        _fail("absolute_paths_required")


def selected_database_url(filename):
    """Read only DATABASE_URL from the bounded explicit file, not environment."""
    path = _absolute_path(filename)
    try:
        from dotenv import dotenv_values
        from sqlalchemy.engine import make_url
        with path.open("rb") as source:
            body = source.read(_MAX_DATABASE_BYTES + 1)
        if len(body) > _MAX_DATABASE_BYTES:
            _fail("invalid_database_config")
        values = dotenv_values(stream=StringIO(body.decode("utf-8")), interpolate=False)
        raw = values.get("DATABASE_URL")
        if not isinstance(raw, str) or not raw:
            _fail("invalid_database_config")
        url = make_url(raw)
        if (url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
                or url.port is None or not 1 <= url.port <= 65535 or url.query):
            _fail("invalid_database_config")
        for value in (url.database, url.username, url.password):
            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                _fail("invalid_database_config")
        return url
    except StartupError:
        raise
    except Exception:
        _fail("invalid_database_config")


def _wall_clock():
    return datetime.now(timezone.utc)


def run(args):
    """Fresh-process caller owns one shared Engine and one configured app.

    Assembly loads configuration but does not probe a provider, database or
    Session. Only server requests may do so. No global cache is cleared/replaced.
    """
    if any(name in sys.modules for name in _INITIALIZED_MODULES):
        _fail("fresh_process_required")
    # Settings folds environment names case-insensitively. Reject aliases rather
    # than letting their insertion order override the explicitly selected URL.
    if (any(os.environ.get(name) for name in _DATABASE_OVERRIDES)
            or any(name != "DATABASE_URL" and name.casefold() == "database_url"
                   for name in os.environ)):
        _fail("unsafe_database_environment")
    auth_path = _absolute_path(args.auth_config)
    if type(args.port) is not int or not 1 <= args.port <= 65535:
        _fail("invalid_arguments")
    url = selected_database_url(args.database_env)
    # Bootstrap before even importing the cached settings/database/application.
    # Other dotenv values never become process environment or authentication input.
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    os.environ.pop("SSLKEYLOGFILE", None)
    square_path = getattr(args, "square_sandbox_config", None)
    if square_path is not None:
        square_path = _absolute_path(square_path)
    owned_engine = None
    failure = None
    try:
        from app.core.database import SessionLocal, engine
        owned_engine = engine
        import uvicorn
        options = dict(config_path=auth_path, auth_session_factory=SessionLocal,
                       monotonic_clock=time.monotonic, wall_clock=_wall_clock)
        if square_path is None:
            from app.main import create_app_from_auth_config
            application = create_app_from_auth_config(**options)
        else:
            from app.square_demo import create_square_demo_app
            application = create_square_demo_app(**options, square_config_path=square_path)
        uvicorn.run(application, host="127.0.0.1", port=args.port, workers=1,
                    reload=False, access_log=False, proxy_headers=False)
    except BaseException as error:
        failure = error
        if isinstance(error, Exception):
            _fail("configured_startup_failed")
        raise
    finally:
        if owned_engine is not None:
            try:
                owned_engine.dispose()
            except Exception:
                # Preserve an existing failure or process-control signal.
                if failure is None:
                    _fail("engine_cleanup_failed")


def main(argv=None):
    try:
        run(parse_arguments(argv))
        return 0
    except StartupError as error:
        print("Configured development startup failed (" + error.code + ").", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception:
        print("Configured development startup failed (startup_failed).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
