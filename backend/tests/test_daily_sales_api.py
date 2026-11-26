"""Daily sales HTTP contract with read-only session doubles; no database access."""

from contextlib import nullcontext
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from app.api.dependencies import get_db
from app.core.config import CorsSettings
from app.main import create_app, create_legacy_development_app
from app.models import Order, OrderItem, Restaurant
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

PATH = "/api/v1/restaurants/1/sales/daily"
DATES = {"start_date": "2026-01-14", "end_date": "2026-01-16"}


@pytest.fixture
def http():
    restaurant = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
    order = Order(id=10, restaurant_id=1, status="completed",
                  created_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
                  completed_at=datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc),
                  recorded_by_user_id=None)
    rows = [
        (order, OrderItem(id=1, restaurant_id=1, order_id=10, menu_item_id=1,
                          quantity=2, sale_price=Decimal("11.50")), 1),
        (order, OrderItem(id=2, restaurant_id=1, order_id=10, menu_item_id=2,
                          quantity=1, sale_price=Decimal("4.00")), 1),
    ]
    state = SimpleNamespace(rows=rows, failure=None, closed=0)

    class ReadOnlySession:
        @property
        def no_autoflush(self):
            return nullcontext()

        def get(self, model, identifier):
            assert model is Restaurant
            if state.failure == "lookup":
                raise SQLAlchemyError("private-database-error-marker")
            return restaurant if identifier == 1 else None

        def execute(self, statement):
            assert statement.is_select
            return iter(state.rows)

    def database_override():
        try:
            yield ReadOnlySession()
        finally:
            state.closed += 1

    app = create_legacy_development_app(CorsSettings(_env_file=None))
    app.dependency_overrides[get_db] = database_override
    with TestClient(app) as client:
        yield client, state


def test_returns_every_day_with_exact_money_strings(http):
    client, state = http
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json() == {
        "start_date": "2026-01-14",
        "end_date": "2026-01-16",
        "restaurant_id": 1,
        "currency": "USD",
        "timezone": "America/Los_Angeles",
        "days": [
            {"date": "2026-01-14", "completed_order_count": 0, "sales_revenue": "0.00"},
            {"date": "2026-01-15", "completed_order_count": 1, "sales_revenue": "27.00"},
            {"date": "2026-01-16", "completed_order_count": 0, "sales_revenue": "0.00"},
        ],
    }
    assert state.closed == 1


@pytest.mark.parametrize("params", [
    {},
    {"start_date": "2026-01-16", "end_date": "2026-01-14"},
    {"start_date": "2026-01-15T00:00", "end_date": "2026-01-16"},
    {"start_date": "2025-01-01", "end_date": "2026-01-02"},  # 367 days
    {**DATES, "restaurant_id": "2"},
])
def test_rejects_invalid_dates_and_extra_keys(http, params):
    client, _ = http
    assert client.get(PATH, params=params).status_code == 422


def test_rejects_repeated_query_keys(http):
    client, _ = http
    url = f"{PATH}?start_date=2026-01-14&start_date=2026-01-14&end_date=2026-01-16"
    assert client.get(url).status_code == 422


def test_missing_restaurant_is_404(http):
    client, _ = http
    response = client.get("/api/v1/restaurants/99/sales/daily", params=DATES)
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}


@pytest.mark.parametrize("failure", ["lookup", "corrupt"])
def test_errors_are_generic_and_leak_nothing(http, failure):
    client, state = http
    if failure == "corrupt":
        state.rows = [(state.rows[0][0], None, None)]  # completed order with no items
    else:
        state.failure = failure
    response = client.get(PATH, params=DATES)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load daily sales."}
    assert "private-database-error-marker" not in response.text


def test_not_exposed_by_the_supported_authenticated_app():
    with TestClient(create_app(CorsSettings(_env_file=None))) as client:
        assert client.get(PATH, params=DATES).status_code == 404
