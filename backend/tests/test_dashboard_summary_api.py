"""HTTP contract tests using read-only session doubles; no database access."""

from contextlib import nullcontext
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_db
from app.core.config import CorsSettings
from app.main import create_legacy_development_app
from app.models import Order, OrderItem, Restaurant


PATH = "/api/v1/restaurants/1/dashboard/summary"
DATES = {"start_date": "2026-01-15", "end_date": "2026-01-15"}
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def http():
    restaurant = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
    order = Order(
        id=10, restaurant_id=1, status="completed",
        created_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
        completed_at=datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc),
        recorded_by_user_id=None,
    )
    rows = [
        (order, OrderItem(id=1, restaurant_id=1, order_id=10, menu_item_id=1,
                         quantity=2, sale_price=Decimal("11.50")), 1),
        (order, OrderItem(id=2, restaurant_id=1, order_id=10, menu_item_id=2,
                         quantity=1, sale_price=Decimal("4.00")), 1),
    ]
    state = SimpleNamespace(restaurant=restaurant, rows=rows, queries=[], events=[], failure=None)

    class ReadOnlySession:
        @property
        def no_autoflush(self):
            return nullcontext()

        def get(self, model, identifier):
            assert model is Restaurant
            state.queries.append(("restaurant", identifier))
            if state.failure == "lookup":
                raise SQLAlchemyError("private-database-error-marker")
            return state.restaurant if identifier == 1 else None

        def execute(self, statement):
            assert statement.is_select
            state.queries.append(("rows", statement))
            if state.failure == "rows":
                raise SQLAlchemyError("private-database-error-marker")
            return iter(state.rows)

    def database_override():
        state.events.append("open")
        try:
            yield ReadOnlySession()
        finally:
            state.events.append("close")

    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    application.dependency_overrides[get_db] = database_override
    with TestClient(application) as client:
        yield client, state, application


def test_http_runs_real_service_repository_and_calculator_with_exact_response(http):
    client, state, _ = http
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "currency": "USD", "timezone": "America/Los_Angeles",
        **DATES, "completed_order_count": 1, "sales_revenue": "27.00",
    }
    assert [query[0] for query in state.queries] == ["restaurant", "rows"]
    assert state.events == ["open", "close"]
    assert state.rows[0][1].sale_price == Decimal("11.50")


def test_existing_restaurant_without_qualifying_sales_is_not_missing(http):
    client, state, _ = http
    state.rows = []
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json()["completed_order_count"] == 0
    assert response.json()["sales_revenue"] == "0.00"


def test_missing_restaurant_returns_404_before_summary_read(http):
    client, state, _ = http
    response = client.get(PATH.replace("/1/", "/2/"), params=DATES)
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert state.queries == [("restaurant", 2)]
    assert state.events == ["open", "close"]


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_restaurant_path_never_queries(http, identifier):
    client, state, _ = http
    response = client.get(PATH.replace("/1/", f"/{identifier}/"), params=DATES)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]
    assert not state.queries


@pytest.mark.parametrize("params", [
    {},
    {"start_date": "2026-01-15"},
    {"end_date": "2026-01-15"},
    {**DATES, "start_date": ""},
    {**DATES, "start_date": "20260115"},
    {**DATES, "start_date": "2026-1-15"},
    {**DATES, "start_date": "2026-02-29"},
    {**DATES, "start_date": "1768435200"},
    {**DATES, "start_date": "2026-01-15T00:00:00Z"},
    {**DATES, "end_date": "2026-01-15T00:00:00"},
    {**DATES, "end_date": "2026-01-15 "},
    {**DATES, "start_date": "2026-01-16"},
    {"start_date": "2024-01-01", "end_date": "2025-01-01"},
    {**DATES, "period": "7d"},
    {**DATES, "status": "completed"},
    {**DATES, "timezone": "UTC"},
    {**DATES, "restaurant_id": "2"},
])
def test_invalid_or_unknown_query_values_return_422_before_data_queries(http, params):
    client, state, _ = http
    response = client.get(PATH, params=params)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert isinstance(errors, list) and errors
    assert all(error["loc"][0] == "query" for error in errors)
    assert not state.queries


@pytest.mark.parametrize(("name", "values"), [
    ("start_date", ["2026-01-15", "2026-01-15"]),
    ("start_date", ["2026-01-15", "2026-01-16"]),
    ("end_date", ["2026-01-15", "2026-01-15"]),
    ("end_date", ["", "2026-01-15"]),
    ("period", ["7d", "30d"]),
])
def test_repeated_query_keys_are_rejected_before_session_dependency(http, name, values):
    client, state, _ = http
    params = [(key, value) for key, value in DATES.items() if key != name]
    params.extend((name, value) for value in values)
    response = client.get(PATH, params=params)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", name]
    assert not state.queries and not state.events


def test_leap_year_366_day_window_is_valid_and_dates_reach_service(http):
    client, state, _ = http
    response = client.get(PATH, params={"start_date": "2024-01-01", "end_date": "2024-12-31"})
    assert response.status_code == 200
    assert response.json()["start_date"] == "2024-01-01"
    assert response.json()["end_date"] == "2024-12-31"
    assert response.json()["sales_revenue"] == "0.00"
    assert len(state.queries) == 2


@pytest.mark.parametrize("failure", ["lookup", "rows"])
def test_sql_errors_are_sanitized_in_response_and_logs_and_retry_recovers(http, caplog, failure):
    client, state, _ = http
    state.failure = failure
    response = client.get(PATH, params=DATES, headers={"Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load dashboard summary."}
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "SQLAlchemyError" in caplog.text
    assert "private-database-error-marker" not in caplog.text + response.text
    assert state.events == ["open", "close"]
    state.failure = None
    recovered = client.get(PATH, params=DATES)
    assert recovered.status_code == 200
    assert recovered.json()["sales_revenue"] == "27.00"
    assert state.events == ["open", "close", "open", "close"]


@pytest.mark.parametrize("problem", [
    "missing_completion", "empty_order", "missing_menu", "wrong_menu",
    "wrong_item_restaurant", "invalid_price", "invalid_timezone",
])
def test_stored_data_failures_return_safe_500_not_partial_totals(http, caplog, problem):
    client, state, _ = http
    order, item, _ = state.rows[0]
    if problem == "missing_completion":
        order.completed_at = None
    elif problem == "empty_order":
        state.rows = [(order, None, None)]
    elif problem == "missing_menu":
        state.rows[0] = (order, item, None)
    elif problem == "wrong_menu":
        state.rows[0] = (order, item, 2)
    elif problem == "wrong_item_restaurant":
        item.restaurant_id = 2
    elif problem == "invalid_price":
        item.sale_price = Decimal("0.001")
    elif problem == "invalid_timezone":
        state.restaurant.timezone = "private-invalid-zone-marker"
    response = client.get(PATH, params=DATES)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load dashboard summary."}
    assert "DashboardSummaryConsistencyError" in caplog.text
    assert "private-invalid-zone-marker" not in response.text + caplog.text
    assert state.events == ["open", "close"]


def test_large_revenue_serializes_as_string_without_rounding(http):
    client, state, _ = http
    for _, item, _ in state.rows:
        item.quantity = 2147483647
        item.sale_price = Decimal("99999999.99")
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json()["completed_order_count"] == 1
    assert response.json()["sales_revenue"] == "429496729357050327.06"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_summary_does_not_expose_write_methods(http, method):
    client, state, _ = http
    response = client.request(method, PATH, params=DATES)
    assert response.status_code == 405
    assert not state.queries


def test_cors_preflight_does_not_open_session_and_success_allows_exact_origin(http):
    client, state, _ = http
    preflight = client.options(PATH, headers={
        "Origin": ORIGIN,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "content-type",
    })
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    assert not state.events
    response = client.get(PATH, params=DATES, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_openapi_documents_required_dates_path_and_exact_response(http):
    client, state, _ = http
    document = client.get("/openapi.json").json()
    route = document["paths"]["/api/v1/restaurants/{restaurant_id}/dashboard/summary"]
    assert set(route) == {"get"}
    operation = route["get"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    parameters = {parameter["name"]: parameter for parameter in operation["parameters"]}
    assert set(parameters) == {"restaurant_id", "start_date", "end_date"}
    for name in DATES:
        assert parameters[name]["required"]
        assert parameters[name]["in"] == "query"
        assert parameters[name]["schema"]["format"] == "date"
    assert parameters["restaurant_id"]["schema"]["maximum"] == 2147483647
    response = operation["responses"]["200"]["content"]["application/json"]["schema"]
    schema = document["components"]["schemas"][response["$ref"].rsplit("/", 1)[1]]
    assert schema["properties"]["sales_revenue"]["type"] == "string"
    assert schema["properties"]["completed_order_count"]["type"] == "integer"
    assert set(schema["required"]) == {
        "restaurant_id", "currency", "timezone", "start_date", "end_date",
        "completed_order_count", "sales_revenue",
    }
    assert not state.queries
