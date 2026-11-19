"""HTTP checks through the real read service using session doubles, not PostgreSQL."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_db
from app.core.config import CorsSettings
from app.main import create_legacy_development_app
from app.models import Ingredient, Order, OrderItem, RecipeItem, Restaurant


PATH = "/api/v1/restaurants/1/inventory/consumption"
DATES = {"start_date": "2026-01-15", "end_date": "2026-01-15"}
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def http():
    restaurant = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
    stamp = datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc)
    order = Order(
        id=1, restaurant_id=1, status="completed", created_at=stamp,
        completed_at=stamp, recorded_by_user_id=None,
    )
    orders = [
        (order, OrderItem(
            id=i, restaurant_id=1, order_id=1, menu_item_id=i,
            quantity=quantity, sale_price=Decimal(price),
        ), 1)
        for i, quantity, price in [(1, 2, "11.50"), (2, 1, "4.00")]
    ]
    ingredients = [
        Ingredient(id=i, restaurant_id=1, name=name, unit="grams",
                   unit_cost=Decimal("0.0030"), is_active=True)
        for i, name in [(1, "Rice"), (2, "Chickpeas"), (3, "Tomato")]
    ]
    recipes = [
        (RecipeItem(
            id=i, restaurant_id=1, menu_item_id=menu_id, ingredient_id=ingredient_id,
            quantity_required=Decimal(amount),
        ), ingredients[ingredient_id - 1])
        for i, menu_id, ingredient_id, amount in [
            (1, 1, 1, "150"), (2, 1, 2, "100"), (3, 1, 3, "50"), (4, 2, 1, "100"),
        ]
    ]
    state = SimpleNamespace(
        restaurant=restaurant, orders=orders, recipes=recipes, queries=[], events=[], failure=None,
    )

    class ReadOnlySession:
        def __init__(self):
            self.reads = 0
            self.autoflush_disabled = False

        @property
        @contextmanager
        def no_autoflush(self):
            self.autoflush_disabled = True
            try:
                yield
            finally:
                self.autoflush_disabled = False

        def get(self, model, identifier):
            assert self.autoflush_disabled and model is Restaurant
            state.queries.append(("restaurant", identifier))
            if state.failure == "lookup":
                raise SQLAlchemyError("private-error-marker")
            return state.restaurant if identifier == 1 else None

        def execute(self, statement):
            assert self.autoflush_disabled and statement.is_select
            self.reads += 1
            assert self.reads <= 2
            kind = "orders" if self.reads == 1 else "recipes"
            state.queries.append((kind, statement))
            if state.failure == kind:
                raise SQLAlchemyError("private-error-marker")
            return iter(state.orders if kind == "orders" else state.recipes)

    def database_override():
        state.events.append("open")
        try:
            yield ReadOnlySession()
        finally:
            state.events.append("close")

    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    application.dependency_overrides[get_db] = database_override
    with TestClient(application) as client:
        yield client, state


def test_exact_response_from_real_service_and_calculator(http):
    client, state = http
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "timezone": "America/Los_Angeles", **DATES,
        "calculation_basis": "current_recipes",
        "ingredients": [
            {"ingredient_id": 1, "name": "Rice", "unit": "grams", "estimated_quantity": "400.0000"},
            {"ingredient_id": 2, "name": "Chickpeas", "unit": "grams", "estimated_quantity": "200.0000"},
            {"ingredient_id": 3, "name": "Tomato", "unit": "grams", "estimated_quantity": "100.0000"},
        ],
    }
    assert [q[0] for q in state.queries] == ["restaurant", "orders", "recipes"]
    assert state.events == ["open", "close"]


def test_existing_restaurant_without_orders_is_empty_not_missing(http):
    client, state = http
    state.orders = []
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "timezone": "America/Los_Angeles", **DATES,
        "calculation_basis": "current_recipes", "ingredients": [],
    }
    assert [q[0] for q in state.queries] == ["restaurant", "orders"]


def test_missing_restaurant_stops_before_report_queries(http):
    client, state = http
    response = client.get(PATH.replace("/1/", "/2/"), params=DATES)
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert state.queries == [("restaurant", 2)]
    assert state.events == ["open", "close"]


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_ids_do_not_query(http, identifier):
    client, state = http
    response = client.get(PATH.replace("/1/", f"/{identifier}/"), params=DATES)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]
    assert not state.queries


@pytest.mark.parametrize("params", [
    {}, {"start_date": "2026-01-15"}, {"end_date": "2026-01-15"},
    {**DATES, "start_date": ""}, {**DATES, "start_date": "20260115"},
    {**DATES, "start_date": "2026-1-15"}, {**DATES, "start_date": "2026-02-29"},
    {**DATES, "start_date": "1768435200"}, {**DATES, "end_date": "2026-01-15T00:00:00Z"},
    {**DATES, "end_date": "2026-01-15 "}, {**DATES, "start_date": "2026-01-16"},
    {"start_date": "2024-01-01", "end_date": "2025-01-01"},
    {**DATES, "period": "7d"}, {**DATES, "status": "completed"},
    {**DATES, "timezone": "UTC"}, {**DATES, "restaurant_id": "2"},
])
def test_invalid_queries_do_not_read_records(http, params):
    client, state = http
    response = client.get(PATH, params=params)
    assert response.status_code == 422
    assert all(error["loc"][0] == "query" for error in response.json()["detail"])
    assert not state.queries


@pytest.mark.parametrize(("name", "values"), [
    ("start_date", ["2026-01-15", "2026-01-15"]),
    ("start_date", ["2026-01-15", "2026-01-16"]),
    ("end_date", ["2026-01-15", "2026-01-15"]),
    ("end_date", ["", "2026-01-15"]),
    ("period", ["7d", "30d"]),
])
def test_duplicate_queries_fail_before_session_dependency(http, name, values):
    client, state = http
    params = [(k, v) for k, v in DATES.items() if k != name]
    params.extend((name, value) for value in values)
    response = client.get(PATH, params=params)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", name]
    assert not state.events and not state.queries


def test_leap_year_period_is_forwarded_and_returns_no_unrelated_usage(http):
    client, _ = http
    dates = {"start_date": "2024-01-01", "end_date": "2024-12-31"}
    response = client.get(PATH, params=dates)
    assert response.status_code == 200
    assert response.json()["ingredients"] == []
    assert {k: response.json()[k] for k in dates} == dates


@pytest.mark.parametrize("failure", ["lookup", "orders", "recipes"])
def test_query_errors_are_safe_allow_cors_and_recover(http, caplog, failure):
    client, state = http
    state.failure = failure
    response = client.get(PATH, params=DATES, headers={"Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load ingredient consumption."}
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "SQLAlchemyError" in caplog.text
    assert "private-error-marker" not in caplog.text + response.text
    assert state.events == ["open", "close"]
    state.failure = None
    recovered = client.get(PATH, params=DATES)
    assert recovered.status_code == 200
    assert recovered.json()["ingredients"][0]["estimated_quantity"] == "400.0000"
    assert state.events == ["open", "close", "open", "close"]


@pytest.mark.parametrize("problem", [
    "missing_completion", "empty_order", "missing_menu", "wrong_menu",
    "wrong_item", "missing_recipe", "missing_ingredient", "wrong_recipe",
    "wrong_ingredient", "duplicate_recipe", "invalid_quantity", "invalid_timezone",
])
def test_inconsistent_records_fail_instead_of_partial_usage(http, caplog, problem):
    client, state = http
    order, item, _ = state.orders[0]
    if problem == "missing_completion":
        order.completed_at = None
    elif problem == "empty_order":
        state.orders = [(order, None, None)]
    elif problem == "missing_menu":
        state.orders[0] = (order, item, None)
    elif problem == "wrong_menu":
        state.orders[0] = (order, item, 2)
    elif problem == "wrong_item":
        item.restaurant_id = 2
    elif problem == "missing_recipe":
        state.recipes = state.recipes[:3]
    elif problem == "missing_ingredient":
        state.recipes[0] = (state.recipes[0][0], None)
    elif problem == "wrong_recipe":
        state.recipes[0][0].restaurant_id = 2
    elif problem == "wrong_ingredient":
        state.recipes[0][1].restaurant_id = 2
    elif problem == "duplicate_recipe":
        state.recipes.append(state.recipes[0])
    elif problem == "invalid_quantity":
        state.recipes[0][0].quantity_required = Decimal("0.00001")
    elif problem == "invalid_timezone":
        state.restaurant.timezone = "private-invalid-zone"
    response = client.get(PATH, params=DATES)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load ingredient consumption."}
    assert "IngredientConsumptionConsistencyError" in caplog.text
    assert "private-invalid-zone" not in response.text + caplog.text
    assert state.events == ["open", "close"]


def test_large_quantities_remain_exact_json_strings(http):
    client, state = http
    for _, item, _ in state.orders:
        item.quantity = 2147483647
    for recipe, _ in state.recipes:
        recipe.quantity_required = Decimal("99999999.9999")
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json()["ingredients"][0]["estimated_quantity"] == "429496729399570503.2706"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_write_methods_are_not_exposed(http, method):
    client, state = http
    response = client.request(method, PATH, params=DATES)
    assert response.status_code == 405
    assert not state.events and not state.queries


def test_cors_preflight_and_allowed_origin(http):
    client, state = http
    preflight = client.options(PATH, headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "content-type",
    })
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    assert not state.events
    response = client.get(PATH, params=DATES, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_openapi_exposes_only_get_with_complete_contract(http):
    client, state = http
    document = client.get("/openapi.json").json()
    route = document["paths"]["/api/v1/restaurants/{restaurant_id}/inventory/consumption"]
    assert set(route) == {"get"}
    operation = route["get"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    parameters = {p["name"]: p for p in operation["parameters"]}
    assert set(parameters) == {"restaurant_id", "start_date", "end_date"}
    assert all(p["required"] for p in parameters.values())
    assert all(parameters[n]["schema"]["format"] == "date" for n in DATES)
    assert parameters["restaurant_id"]["schema"]["maximum"] == 2147483647
    schema_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    schema = document["components"]["schemas"][schema_ref.rsplit("/", 1)[-1]]
    assert set(schema["required"]) == {
        "restaurant_id", "timezone", "start_date", "end_date", "calculation_basis", "ingredients",
    }
    assert schema["properties"]["calculation_basis"]["const"] == "current_recipes"
    row_ref = schema["properties"]["ingredients"]["items"]["$ref"]
    row_schema = document["components"]["schemas"][row_ref.rsplit("/", 1)[-1]]
    assert row_schema["properties"]["estimated_quantity"]["type"] == "string"
    assert not state.events and not state.queries
