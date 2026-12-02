"""Demo receipt route HTTP contract with a session double and a stubbed service."""

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api import demo_inventory_receipts as route
from app.api.dependencies import get_db
from app.core.config import CorsSettings
from app.main import create_app, create_legacy_development_app
from app.services.inventory_receipt import InventoryReceiptError, InventoryReceiptResult

PATH = "/api/v1/restaurants/2/ingredients/40/inventory/receipts"
BODY = {
    "idempotency_key": "0b6f1d0e-2b9c-5c1e-9f43-1d2a7e6b5c10",
    "quantity": "30000.0000",
    "unit": "grams",
    "reason": "Invoice DDG-26-0917 (read by the assistant, approved by the manager)",
}


@pytest.fixture
def http(monkeypatch):
    state = SimpleNamespace(actor=7, restaurant=True, calls=[], outcome=None, rollbacks=0,
                            replayed=False)

    class FakeSession:
        def scalar(self, statement):
            return state.actor

        def get(self, model, identifier):
            return object() if state.restaurant else None

        def rollback(self):
            state.rollbacks += 1

    def database_override():
        yield FakeSession()

    def fake_service(session, restaurant_id, actor_id, request):
        state.calls.append((restaurant_id, actor_id, request))
        if isinstance(state.outcome, Exception):
            raise state.outcome
        return InventoryReceiptResult(
            restaurant_id=restaurant_id, ingredient_id=request.ingredient_id,
            operation_id=11, movement_id=12, quantity_received=request.quantity,
            unit=request.unit, created_at=datetime(2026, 12, 1, 18, tzinfo=timezone.utc),
            replayed=state.replayed,
        )

    monkeypatch.setattr(route, "record_inventory_receipt", fake_service)
    app = create_legacy_development_app(CorsSettings(_env_file=None))
    app.dependency_overrides[get_db] = database_override
    with TestClient(app) as client:
        yield client, state


def test_records_receipt_for_the_path_ingredient_by_the_manager(http):
    client, state = http
    response = client.post(PATH, json=BODY)

    assert response.status_code == 201
    assert response.json() == {
        "restaurant_id": 2, "ingredient_id": 40, "operation_id": 11, "movement_id": 12,
        "quantity_received": "30000.0000", "unit": "grams",
        "created_at": "2026-12-01T18:00:00Z", "replayed": False,
    }
    (restaurant_id, actor_id, request), = state.calls
    assert (restaurant_id, actor_id, request.ingredient_id) == (2, 7, 40)
    assert request.quantity == Decimal("30000.0000") and request.reason == BODY["reason"]
    assert state.rollbacks == 1  # the service gets a fresh session


def test_replay_is_reported_as_201_with_replayed_true(http):
    client, state = http
    state.replayed = True
    response = client.post(PATH, json=BODY)
    assert response.status_code == 201
    assert response.json()["replayed"] is True


@pytest.mark.parametrize("change", [
    {"quantity": 30000},              # JSON number, not decimal text
    {"quantity": "0"},
    {"quantity": "-5"},
    {"quantity": "1.23456"},
    {"idempotency_key": "not-a-uuid"},
    {"idempotency_key": "0b6f1d0e2b9c5c1e9f431d2a7e6b5c10"},  # unhyphenated
    {"unit": "   "},
    {"reason": ""},
    {"ingredient_id": 40},            # comes from the path only
])
def test_invalid_body_is_422_and_records_nothing(http, change):
    client, state = http
    response = client.post(PATH, json={**BODY, **change})
    assert response.status_code == 422
    assert state.calls == []


def test_missing_field_is_422(http):
    client, state = http
    assert client.post(PATH, json={k: v for k, v in BODY.items() if k != "reason"}).status_code == 422
    assert state.calls == []


def test_ingredient_outside_restaurant_is_404(http):
    client, state = http
    state.outcome = InventoryReceiptError("ingredient_not_found")
    response = client.post(PATH, json=BODY)
    assert response.status_code == 404
    assert response.json() == {"detail": "Ingredient not found."}


def test_missing_restaurant_is_404_without_calling_the_service(http):
    client, state = http
    state.actor, state.restaurant = None, False
    assert client.post(PATH, json=BODY).json() == {"detail": "Ingredient not found."}
    assert state.calls == []


def test_restaurant_without_manager_is_409(http):
    client, state = http
    state.actor = None
    response = client.post(PATH, json=BODY)
    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "actor_not_eligible"}}
    assert state.calls == []


@pytest.mark.parametrize("code", sorted(route.CONFLICT_CODES))
def test_service_refusals_are_409_with_their_code(http, code):
    client, state = http
    state.outcome = InventoryReceiptError(code)
    response = client.post(PATH, json=BODY)
    assert response.status_code == 409
    assert response.json() == {"detail": {"code": code}}


@pytest.mark.parametrize("outcome", [
    InventoryReceiptError("fresh_session_required"),
    InventoryReceiptError("retry_conflict"),
    SQLAlchemyError("private-database-error-marker"),
])
def test_internal_failures_are_500_without_details(http, outcome):
    client, state = http
    state.outcome = outcome
    response = client.post(PATH, json=BODY)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to record the receipt."}
    assert "private-database-error-marker" not in response.text


def test_authenticated_app_does_not_expose_the_route():
    with TestClient(create_app(CorsSettings(_env_file=None))) as client:
        assert client.post(PATH, json=BODY).status_code == 404
