"""HTTP verification with real service/calculator and a read-only session double."""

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
from app.models import Ingredient, Inventory, MenuItem, RecipeItem, Restaurant


PATH = "/api/v1/restaurants/1/inventory/shortages/preview"
PLAN = {"items": [{"menu_item_id": 1, "quantity": 40}, {"menu_item_id": 2, "quantity": 10}]}
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def http():
    restaurant = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
    menus = [
        MenuItem(id=i, restaurant_id=1, name="Menu", category="Main",
                 price=Decimal("4.00"), is_active=False) for i in [1, 2]
    ]
    ingredients = {
        i: Ingredient(id=i, restaurant_id=1, name=name, unit="grams",
                      unit_cost=Decimal("0.0030"), is_active=False)
        for i, name in [(1, "Rice"), (2, "Chickpeas"), (3, "Tomato")]
    }
    recipes = [
        (RecipeItem(id=i, restaurant_id=1, menu_item_id=menu_id,
                    ingredient_id=ingredient_id, quantity_required=Decimal(amount)),
         ingredients[ingredient_id])
        for i, menu_id, ingredient_id, amount in [
            (1, 1, 1, "150"), (2, 1, 2, "100"), (3, 1, 3, "50"), (4, 2, 1, "100"),
        ]
    ]
    stock = [
        Inventory(id=i, restaurant_id=1, ingredient_id=i, quantity_on_hand=Decimal(amount),
                  updated_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc))
        for i, amount in [(1, "5000"), (2, "3000"), (3, "2000")]
    ]
    state = SimpleNamespace(
        restaurant=restaurant, menus=menus, recipes=recipes, inventory=stock,
        queries=[], events=[], failure=None,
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

        def _read(self, statement, method):
            assert self.autoflush_disabled and statement.is_select
            assert self.reads < 3
            kind = ["menus", "recipes", "inventory"][self.reads]
            assert method == ["scalars", "execute", "scalars"][self.reads]
            self.reads += 1
            state.queries.append((kind, statement))
            if state.failure == kind:
                raise SQLAlchemyError("private-error-marker")
            return iter(getattr(state, kind))

        def scalars(self, statement):
            return self._read(statement, "scalars")

        def execute(self, statement):
            return self._read(statement, "execute")

    def database_override():
        state.events.append("open")
        session = ReadOnlySession()
        try:
            yield session
        finally:
            assert not session.autoflush_disabled
            state.events.append("close")

    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    application.dependency_overrides[get_db] = database_override
    with TestClient(application) as client:
        yield client, state


def test_exact_response_and_repeat_preview_do_not_change_records(http):
    client, state = http
    objects = [state.restaurant, *state.menus, *state.inventory,
               *(r for pair in state.recipes for r in pair)]
    before = [dict(vars(obj)) for obj in objects]
    expected = {
        "restaurant_id": 1, "calculation_basis": "current_recipes_and_saved_stock",
        **PLAN,
        "ingredients": [
            {"ingredient_id": i, "name": name, "unit": "grams",
             "required_quantity": required, "quantity_on_hand": stock,
             "shortage_quantity": shortage, "stock_updated_at": "2026-01-15T18:00:00Z",
             "status": status}
            for i, name, required, stock, shortage, status in [
                (1, "Rice", "7000.0000", "5000.0000", "2000.0000", "shortage"),
                (2, "Chickpeas", "4000.0000", "3000.0000", "1000.0000", "shortage"),
                (3, "Tomato", "2000.0000", "2000.0000", "0.0000", "sufficient"),
            ]
        ],
    }
    for _ in range(2):
        response = client.post(PATH, json=PLAN)
        assert response.status_code == 200 and response.json() == expected
    assert [q[0] for q in state.queries] == ["restaurant", "menus", "recipes", "inventory"] * 2
    assert state.events == ["open", "close"] * 2
    assert [dict(vars(obj)) for obj in objects] == before


def test_missing_stock_and_recorded_zero_remain_distinct(http):
    client, state = http
    state.inventory = state.inventory[:1]
    state.inventory[0].quantity_on_hand = Decimal("0")
    response = client.post(PATH, json=PLAN)
    assert response.status_code == 200
    rows = response.json()["ingredients"]
    assert rows[0]["quantity_on_hand"] == "0.0000"
    assert rows[0]["shortage_quantity"] == "7000.0000"
    assert rows[0]["status"] == "shortage"
    for row in rows[1:]:
        assert row["status"] == "unknown_stock"
        assert row["quantity_on_hand"] is row["shortage_quantity"] is row["stock_updated_at"] is None


def test_missing_restaurant_stops_before_child_queries(http):
    client, state = http
    response = client.post(PATH.replace("/1/", "/2/"), json=PLAN)
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert state.queries == [("restaurant", 2)] and state.events == ["open", "close"]


def test_missing_planned_menu_returns_not_found_instead_of_partial_preview(http):
    client, state = http
    state.menus.pop()
    response = client.post(PATH, json=PLAN)
    assert response.status_code == 404
    assert response.json() == {"detail": "One or more planned menu items were not found in this restaurant."}
    assert state.events == ["open", "close"]


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_path_ids_never_read_records(http, identifier):
    client, state = http
    response = client.post(PATH.replace("/1/", f"/{identifier}/"), json=PLAN)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]
    assert not state.queries


@pytest.mark.parametrize("body", [
    {}, [], None, {"items": []}, {"items": None},
    {"items": [{"menu_item_id": 1}]},
    {"items": [{"quantity": 1}]},
    {"items": [{"menu_item_id": 1, "quantity": 1}] * 2},
    {"items": [{"menu_item_id": i, "quantity": 1} for i in range(1, 102)]},
    {**PLAN, "restaurant_id": 2}, {**PLAN, "forecast": True},
    {**PLAN, "quantity_on_hand": "5000"},
    {"items": [{"menu_item_id": 1, "quantity": 1, "unit": "grams"}]},
])
def test_invalid_body_does_not_read_records(http, body):
    client, state = http
    response = client.post(PATH, json=body)
    assert response.status_code == 422
    assert all(error["loc"][0] == "body" for error in response.json()["detail"])
    assert not state.queries


@pytest.mark.parametrize("field", ["menu_item_id", "quantity"])
@pytest.mark.parametrize("value", [0, -1, True, 1.5, "1", 2147483648, None])
def test_plan_requires_strict_positive_int32_values(http, field, value):
    client, state = http
    response = client.post(PATH, json={"items": [{"menu_item_id": 1, "quantity": 1, field: value}]})
    assert response.status_code == 422 and not state.queries


def test_malformed_json_is_rejected_without_queries(http):
    client, state = http
    response = client.post(PATH, content='{"items":', headers={"Content-Type": "application/json"})
    assert response.status_code == 422 and not state.queries


@pytest.mark.parametrize("params", [
    {"start_date": "2026-01-15"}, {"restaurant_id": "2"}, {"forecast": "true"},
    [("quantity", "1"), ("quantity", "2")],
])
def test_query_overrides_fail_before_database_dependency(http, params):
    client, state = http
    response = client.post(PATH, json=PLAN, params=params)
    assert response.status_code == 422
    assert all(error["loc"][0] == "query" for error in response.json()["detail"])
    assert not state.queries and not state.events


@pytest.mark.parametrize("failure", ["lookup", "menus", "recipes", "inventory"])
def test_database_errors_are_safe_cors_compatible_and_recover(http, caplog, failure):
    client, state = http
    state.failure = failure
    response = client.post(PATH, json=PLAN, headers={"Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to calculate inventory shortages."}
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "SQLAlchemyError" in caplog.text
    assert "private-error-marker" not in response.text + caplog.text
    assert state.events == ["open", "close"]
    state.failure = None
    assert client.post(PATH, json=PLAN).status_code == 200
    assert state.events == ["open", "close"] * 2


@pytest.mark.parametrize("problem", [
    "missing_recipe", "missing_ingredient", "wrong_menu", "wrong_recipe",
    "wrong_ingredient", "wrong_stock", "duplicate_recipe", "duplicate_stock",
    "invalid_quantity", "naive_timestamp",
])
def test_inconsistent_records_fail_safely_without_partial_results(http, caplog, problem):
    client, state = http
    if problem == "missing_recipe":
        state.recipes.pop()
    elif problem == "missing_ingredient":
        state.recipes[0] = (state.recipes[0][0], None)
    elif problem == "wrong_menu":
        state.menus[0].restaurant_id = 2
    elif problem == "wrong_recipe":
        state.recipes[0][0].restaurant_id = 2
    elif problem == "wrong_ingredient":
        state.recipes[0][1].restaurant_id = 2
    elif problem == "wrong_stock":
        state.inventory[0].restaurant_id = 2
    elif problem == "duplicate_recipe":
        state.recipes.append(state.recipes[0])
    elif problem == "duplicate_stock":
        state.inventory.append(state.inventory[0])
    elif problem == "invalid_quantity":
        state.recipes[0][0].quantity_required = Decimal("0.00001")
    elif problem == "naive_timestamp":
        state.inventory[0].updated_at = datetime(2026, 1, 15)
    response = client.post(PATH, json=PLAN)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to calculate inventory shortages."}
    assert "InventoryShortageConsistencyError" in caplog.text
    assert state.events == ["open", "close"]


def test_large_aggregate_remains_an_exact_string(http):
    client, state = http
    for recipe, _ in state.recipes:
        recipe.quantity_required = Decimal("99999999.9999")
    plan = {"items": [{"menu_item_id": i, "quantity": 2147483647} for i in [1, 2]]}
    response = client.post(PATH, json=plan)
    assert response.status_code == 200
    row = response.json()["ingredients"][0]
    assert row["required_quantity"] == "429496729399570503.2706"
    assert row["shortage_quantity"] == "429496729399565503.2706"


@pytest.mark.parametrize("method", ["GET", "PUT", "PATCH", "DELETE"])
def test_only_post_preview_is_exposed(http, method):
    client, state = http
    response = client.request(method, PATH)
    assert response.status_code == 405
    assert not state.events and not state.queries


def test_cors_preflight_and_preview(http):
    client, state = http
    response = client.options(PATH, headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert response.status_code == 200 and not state.events
    assert response.headers["access-control-allow-origin"] == ORIGIN
    response = client.post(PATH, json=PLAN, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_openapi_describes_post_plan_and_exact_nullable_response(http):
    client, state = http
    document = client.get("/openapi.json").json()
    path = document["paths"]["/api/v1/restaurants/{restaurant_id}/inventory/shortages/preview"]
    assert set(path) == {"post"}
    operation = path["post"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    assert len(operation["parameters"]) == 1
    parameter = operation["parameters"][0]
    assert parameter["name"] == "restaurant_id" and parameter["required"]
    assert parameter["schema"]["maximum"] == 2147483647
    schemas = document["components"]["schemas"]
    body = operation["requestBody"]
    assert body["required"]
    request_ref = body["content"]["application/json"]["schema"]["$ref"]
    request_schema = schemas[request_ref.rsplit("/", 1)[-1]]
    assert request_schema["required"] == ["items"] and request_schema["additionalProperties"] is False
    assert request_schema["properties"]["items"]["minItems"] == 1
    assert request_schema["properties"]["items"]["maxItems"] == 100
    ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    response = schemas[ref.rsplit("/", 1)[-1]]
    assert set(response["required"]) == {"restaurant_id", "calculation_basis", "items", "ingredients"}
    assert response["properties"]["calculation_basis"]["const"] == "current_recipes_and_saved_stock"
    row_ref = response["properties"]["ingredients"]["items"]["$ref"]
    row = schemas[row_ref.rsplit("/", 1)[-1]]
    assert set(row["required"]) == {
        "ingredient_id", "name", "unit", "required_quantity", "quantity_on_hand",
        "shortage_quantity", "stock_updated_at", "status",
    }
    assert row["properties"]["required_quantity"]["type"] == "string"
    for field in ["quantity_on_hand", "shortage_quantity"]:
        assert {s["type"] for s in row["properties"][field]["anyOf"]} == {"string", "null"}
    assert not state.queries and not state.events
