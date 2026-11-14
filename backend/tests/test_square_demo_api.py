"""Offline acceptance of the restricted demo composition, with two restaurant identities."""

from datetime import date, datetime, timezone
import json
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app import square_demo
from app.api import square_demo as endpoint
from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.core.config import CorsSettings
from app.core.square_demo_config import load_square_demo_connections
from app.main import create_app
from app.services.square_sandbox_preview import (
    SquareSandboxDayPreview, SquareSandboxOrderPreview, SquareSandboxPreviewError,
)
from test_current_user_api import IDENTITY, HEADERS, no_network_or_database, setup as account_setup


ORIGIN = "http://127.0.0.1:5173"
PATH = endpoint.PREVIEW_PATH
DAY = date(2026, 11, 14)
DEFAULT = dict(restaurant_id=2, location_id="Harbor", access_token="private-harbor",
               timezone="UTC", currency="USD")
OTHER = dict(DEFAULT, restaurant_id=3, location_id="Bayside", access_token="private-bayside",
             timezone="America/Los_Angeles")


def private_file(tmp_path, rows):
    path = tmp_path / "connections.json"
    path.write_text(json.dumps(rows))
    path.chmod(0o600)
    return path


@pytest.fixture
def demo(account_setup, tmp_path, monkeypatch):
    state = account_setup
    settings = CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN],
                            cors_auth_context_enabled=True, cors_low_stock_enabled=True,
                            cors_movement_history_enabled=True)
    monkeypatch.setattr(square_demo, "get_cors_settings", lambda: settings)
    monkeypatch.setattr(square_demo, "load_cognito_runtime", lambda *args, **kwargs: state.runtime)
    app = square_demo.create_square_demo_app(
        config_path=object(), square_config_path=private_file(tmp_path, [DEFAULT, OTHER]),
        auth_session_factory=state.factory, monotonic_clock=object(), wall_clock=object(),
    )

    def reader(**kwargs):
        session = state.sessions[-1]
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
        total = {"Harbor": 1200, "Bayside": 985}[kwargs["location_id"]]
        return SquareSandboxDayPreview(
            kwargs["location_id"], kwargs["local_date"], kwargs["timezone_name"], kwargs["currency"],
            (SquareSandboxOrderPreview("provider-id", datetime(2026, 11, 14, 18, tzinfo=timezone.utc),
                                       total),),
        )

    preview = Mock(side_effect=reader)
    monkeypatch.setattr(endpoint, "preview_square_sandbox_orders", preview)
    with TestClient(app) as client:
        yield client, state, preview


def test_uses_verified_restaurant_mapping_with_exact_totals_and_closed_session(demo):
    client, state, read = demo
    second = VerifiedCognitoIdentity(IDENTITY.issuer, "second-manager")

    def verify(token):
        if token == "second-test-token":
            return second
        assert token == "synthetic-token"
        return IDENTITY

    def resolve(_session, identity):
        assert identity in (IDENTITY, second)
        config, user_id = (DEFAULT, 1) if identity == IDENTITY else (OTHER, 2)
        return {
            "user": {"id": user_id, "name": f"Manager {user_id}", "role": "manager"},
            "restaurant": {"id": config["restaurant_id"], "name": config["location_id"],
                           "timezone": "UTC", "currency": "USD"},
        }

    state.runtime.verify.side_effect = verify
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("app.api.auth.resolve_current_user", resolve)
        _check_separate_restaurants(client, read)


def _check_separate_restaurants(client, read):
    for config, amount, headers in (
        (DEFAULT, "1200", HEADERS),
        (OTHER, "985", {"Authorization": "Bearer second-test-token"}),
        (DEFAULT, "1200", HEADERS),
    ):
        restaurant_id, location = config["restaurant_id"], config["location_id"]
        response = client.get(PATH, headers=headers, params={"date": DAY.isoformat()})
        assert response.status_code == 200, response.json()
        assert response.headers["cache-control"] == "no-store"
        assert response.json() == {
            "source": "square_sandbox", "restaurant_id": restaurant_id, "local_date": DAY.isoformat(),
            "timezone": config["timezone"], "currency": "USD", "completed_order_count": 1,
            "square_order_total_minor_units": amount,
        }
        read.assert_called_with(
            access_token=config["access_token"], location_id=location, local_date=DAY,
            timezone_name=config["timezone"], currency="USD",
        )
    assert read.call_count == 3


@pytest.mark.parametrize("updates, status", [
    ({"role": "staff"}, 403), ({"user_is_active": False}, 403),
    ({"state": "disabled"}, 403), ({"restaurant_id": 4, "user_restaurant_id": 4}, 404),
    ({"currency": "CAD"}, 500),
])
def test_ineligible_unconfigured_and_currency_mismatch_never_call_square(demo, updates, status):
    client, state, read = demo
    state.rows[0].update(updates)
    response = client.get(PATH, headers=HEADERS, params={"date": DAY.isoformat()})
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    read.assert_not_called()


def test_signed_out_never_looks_up_account_or_square(demo):
    client, state, read = demo
    response = client.get(PATH, params={"date": DAY.isoformat()})
    assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"
    assert not state.events
    read.assert_not_called()


@pytest.mark.parametrize("query, body", [
    ("", b""), ("date=2026-02-29", b""), ("date=20261114", b""),
    ("date=9999-12-31", b""), ("date=2026-11-14&date=2026-11-14", b""),
    ("date=2026-11-14&restaurant_id=3", b""), ("date=2026-11-14&location_id=Bayside", b""),
    ("date=2026-11-14", b'{"access_token":"foreign"}'),
])
def test_rejects_extra_or_malformed_input_before_square(demo, query, body):
    client, _, read = demo
    response = client.request("GET", f"{PATH}?{query}", headers=HEADERS, content=body)
    assert response.status_code == 422
    read.assert_not_called()


def test_cleanup_failure_stops_preview(demo):
    _, state, read = demo

    def broken_factory():
        session = original_factory()
        session.close.side_effect = RuntimeError("private database message")
        return session

    original_factory = state.factory
    app = endpoint.create_square_demo_router(
        auth_runtime=state.runtime, auth_session_factory=broken_factory,
        connections={2: endpoint.SquareDemoConnection.model_validate(DEFAULT)},
    )
    application = FastAPI()
    application.include_router(app)
    with TestClient(application) as isolated:
        response = isolated.get(PATH, headers=HEADERS, params={"date": DAY.isoformat()})
    assert response.status_code == 503
    assert "private" not in response.text
    read.assert_not_called()


@pytest.mark.parametrize("failure", [SquareSandboxPreviewError("private provider response"),
                                    RuntimeError("private provider response")])
def test_upstream_errors_are_sanitized(demo, failure):
    client, _, read = demo
    read.side_effect = failure
    response = client.get(PATH, headers=HEADERS, params={"date": DAY.isoformat()})
    assert response.status_code == (502 if isinstance(failure, SquareSandboxPreviewError) else 500)
    assert "private" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_restricted_routes_and_cors(demo):
    client, state, read = demo
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/restaurants/2/inventory/low-stock").status_code == 401
    assert client.get("/api/v1/restaurants/2/ingredients/1/inventory/history").status_code == 401
    assert client.get("/api/v1/restaurants").status_code == 404
    assert client.post("/api/v1/restaurants").status_code == 404
    assert client.get("/api/v1/restaurants/2/orders").status_code == 404
    preflight = {"Origin": ORIGIN, "Access-Control-Request-Method": "GET",
                 "Access-Control-Request-Headers": "authorization"}
    allowed = client.options(PATH, headers=preflight)
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "authorization" in allowed.headers["access-control-allow-headers"].lower()
    denied = client.options(PATH, headers={**preflight, "Origin": "https://external.invalid"})
    assert denied.status_code == 400 and "access-control-allow-origin" not in denied.headers
    assert client.options(PATH, headers={**preflight, "Access-Control-Request-Method": "POST"}).status_code == 400
    assert client.options(PATH + "/etc", headers=preflight).status_code == 400
    assert not state.events
    read.assert_not_called()
    with TestClient(create_app()) as full:
        assert full.get(PATH).status_code == 404


@pytest.mark.parametrize("rows", [
    [],
    [DEFAULT, DEFAULT],
    [DEFAULT, dict(OTHER, location_id=DEFAULT["location_id"])],
    [dict(DEFAULT, restaurant_id="2")],
    [dict(DEFAULT, access_token="bad token")],
    [dict(DEFAULT, timezone="bad/timezone")],
    [dict(DEFAULT, host="https://external.invalid")],
])
def test_rejects_ambiguous_or_invalid_config(tmp_path, rows):
    with pytest.raises(ValueError, match="^Invalid private Square Sandbox configuration"):
        load_square_demo_connections(private_file(tmp_path, rows))


def test_private_file_permissions_and_symlink(tmp_path):
    path = private_file(tmp_path, [DEFAULT])
    link = tmp_path / "linked.json"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        load_square_demo_connections(link)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        load_square_demo_connections(path)
