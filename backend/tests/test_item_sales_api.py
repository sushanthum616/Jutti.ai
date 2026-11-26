"""Item sales HTTP contract with read-only session doubles; no database access."""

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

PATH = "/api/v1/restaurants/1/sales/items"
DATES = {"start_date": "2026-01-15", "end_date": "2026-01-15"}


class Result:
    """Like SQLAlchemy's Result: iterable, and has keys() (so dict(result) would break)."""

    def __init__(self, rows):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)

    def keys(self):
        return ["id", "name"]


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
    state = SimpleNamespace(rows=rows, names=[(1, "Margherita"), (2, "Soda")], failure=None)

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
            # The first query reads order rows; the second reads menu item names.
            if "menu_items.name" in str(statement) and "orders" not in str(statement):
                return Result(state.names)
            return Result(state.rows)

    def database_override():
        yield ReadOnlySession()

    app = create_legacy_development_app(CorsSettings(_env_file=None))
    app.dependency_overrides[get_db] = database_override
    with TestClient(app) as client:
        yield client, state


def test_returns_ranked_items_with_range_totals(http):
    client, _ = http
    response = client.get(PATH, params={**DATES, "limit": 1})
    assert response.status_code == 200
    assert response.json() == {
        "start_date": "2026-01-15",
        "end_date": "2026-01-15",
        "limit": 1,
        "restaurant_id": 1,
        "currency": "USD",
        "timezone": "America/Los_Angeles",
        "completed_order_count": 1,
        "sales_revenue": "27.00",
        "items_sold": 2,
        "items": [{"menu_item_id": 1, "name": "Margherita", "units_sold": 2,
                   "order_count": 1, "sales_revenue": "23.00"}],
    }


def test_limit_defaults_to_ten(http):
    client, _ = http
    body = client.get(PATH, params=DATES).json()
    assert body["limit"] == 10 and len(body["items"]) == 2


@pytest.mark.parametrize("params", [
    {},
    {**DATES, "limit": 0},
    {**DATES, "limit": 501},
    {**DATES, "limit": "ten"},
    {"start_date": "2026-01-16", "end_date": "2026-01-15"},
    {**DATES, "sort": "revenue"},
])
def test_rejects_invalid_input(http, params):
    client, _ = http
    assert client.get(PATH, params=params).status_code == 422


def test_missing_restaurant_is_404(http):
    client, _ = http
    assert client.get("/api/v1/restaurants/99/sales/items", params=DATES).status_code == 404


@pytest.mark.parametrize("failure", ["lookup", "missing_name"])
def test_errors_are_generic_and_leak_nothing(http, failure):
    client, state = http
    if failure == "missing_name":
        state.names = [(1, "Margherita")]
    else:
        state.failure = failure
    response = client.get(PATH, params=DATES)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load item sales."}
    assert "private-database-error-marker" not in response.text


def test_not_exposed_by_the_supported_authenticated_app():
    with TestClient(create_app(CorsSettings(_env_file=None))) as client:
        assert client.get(PATH, params=DATES).status_code == 404
