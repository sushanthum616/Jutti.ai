"""HTTP boundaries using the real low-stock service and scalar repository."""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.dependencies import get_db
from app.api import inventory as inventory_api
from app.core.config import CorsSettings
from app.main import create_app


PATH = "/api/v1/restaurants/1/inventory/low-stock"
ORIGIN = "http://127.0.0.1:5173"
STAMP = datetime(2026, 1, 15, 10, tzinfo=timezone(timedelta(hours=-8)))
FACT_FIELDS = (
    "row_id", "restaurant_id", "ingredient_id", "name", "unit", "is_active",
    "quantity_on_hand", "updated_at", "threshold_quantity",
)


def fact(tag=None, **values):
    return {"selected_restaurant_id": 1, "fact_tag": tag,
            **dict.fromkeys(FACT_FIELDS), **values}


def saved_facts():
    rows = []
    # Unsorted source facts cover status priority, explicit zero, and absent pairs.
    for identifier, active, quantity, threshold in [
        (7, True, None, None), (6, True, "99999999.9999", "0"),
        (5, True, "0", "0"), (4, True, "10", "10"),
        (3, True, "3.5", None), (2, True, None, "5"),
        (1, False, "1", "2"),
    ]:
        rows.append(fact("ingredient", row_id=identifier, restaurant_id=1,
                         name=f"Synthetic {identifier}", unit="grams", is_active=active))
        if quantity is not None:
            rows.append(fact("inventory", row_id=identifier + 10, restaurant_id=1,
                             ingredient_id=identifier, quantity_on_hand=Decimal(quantity),
                             updated_at=STAMP))
        if threshold is not None:
            rows.append(fact("threshold", row_id=identifier + 20, restaurant_id=1,
                             ingredient_id=identifier, threshold_quantity=Decimal(threshold),
                             unit="grams"))
    return rows


@pytest.fixture
def http():
    state = SimpleNamespace(rows=saved_facts(), queries=[], events=[], failure=None)

    class ReadOnlySession:
        def __init__(self):
            self.suppressed = False

        @property
        @contextmanager
        def no_autoflush(self):
            self.suppressed = True
            try:
                yield
            finally:
                self.suppressed = False

        def execute(self, statement):
            assert self.suppressed and statement.is_select
            state.queries.append(statement)
            if state.failure is not None:
                raise state.failure
            return self

        def mappings(self):
            assert self.suppressed
            return iter(state.rows)

        def commit(self):
            pytest.fail("Assessment must not commit")

        def flush(self):
            pytest.fail("Assessment must not flush")

        def rollback(self):
            pytest.fail("Assessment must not roll back")

    def database_override():
        state.events.append("open")
        session = ReadOnlySession()
        try:
            yield session
        finally:
            assert not session.suppressed
            state.events.append("close")

    application = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    application.dependency_overrides[get_db] = database_override
    with TestClient(application) as client:
        yield client, state


def test_exact_response_one_select_per_request_and_unchanged_facts(http):
    client, state = http
    before = deepcopy(state.rows)
    expected = {
        "restaurant_id": 1, "calculation_basis": "saved_stock_and_configured_thresholds",
        "ingredients": [
            {"ingredient_id": identifier, "name": f"Synthetic {identifier}",
             "unit": "grams", "is_active": active, "quantity_on_hand": quantity,
             "stock_updated_at": "2026-01-15T18:00:00Z" if quantity is not None else None,
             "threshold_quantity": threshold,
             "threshold_unit": "grams" if threshold is not None else None,
             "status": status}
            for identifier, active, quantity, threshold, status in [
                (1, False, "1.0000", "2.0000", "inactive"),
                (2, True, None, "5.0000", "unknown_stock"),
                (3, True, "3.5000", None, "unconfigured"),
                (4, True, "10.0000", "10.0000", "low_stock"),
                (5, True, "0.0000", "0.0000", "low_stock"),
                (6, True, "99999999.9999", "0.0000", "above_threshold"),
                (7, True, None, None, "unknown_stock"),
            ]
        ],
    }
    for _ in range(2):
        response = client.get(PATH)
        assert response.status_code == 200 and response.json() == expected
    assert len(state.queries) == 2
    assert state.events == ["open", "close"] * 2 and state.rows == before


def test_missing_restaurant_and_valid_empty_assessment_are_distinct(http):
    client, state = http
    state.rows = []
    response = client.get(PATH)
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    state.rows = [fact()]
    response = client.get(PATH)
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "calculation_basis": "saved_stock_and_configured_thresholds",
        "ingredients": [],
    }
    assert len(state.queries) == 2 and state.events == ["open", "close"] * 2


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_path_never_executes_sql(http, identifier):
    client, state = http
    response = client.get(PATH.replace("/1/", f"/{identifier}/"))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]
    assert not state.queries


def test_maximum_path_identifier_is_accepted(http):
    client, state = http
    state.rows = [fact(selected_restaurant_id=2147483647)]
    response = client.get(PATH.replace("/1/", "/2147483647/"))
    assert response.status_code == 200 and response.json()["restaurant_id"] == 2147483647
    assert len(state.queries) == 1


@pytest.mark.parametrize("params", [
    {"restaurant_id": "2"}, {"ingredient_id": "1"}, {"start_date": "2026-01-15"},
    {"quantity_on_hand": "100"}, {"threshold_quantity": "100"}, {"unit": "kg"},
    {"role": "admin"}, {"limit": "1"}, [("status", "inactive"), ("status", "low_stock")],
    [("", "")],
])
def test_any_query_is_rejected_before_database_dependency(http, params):
    client, state = http
    response = client.get(PATH, params=params)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail and all(error["loc"][0] == "query" for error in detail)
    assert all(error["type"] == "extra_forbidden" for error in detail)
    if isinstance(params, list) and params[0][0] == "status":
        assert detail[0]["input"] == ["inactive", "low_stock"]
    assert not state.queries and not state.events


@pytest.mark.parametrize("content", [
    '{"restaurant_id":2,"quantity_on_hand":"100","threshold_quantity":"100","role":"admin"}',
    '{"malformed":',
])
def test_get_body_does_not_override_saved_facts(http, content):
    client, state = http
    expected = client.get(PATH).json()
    response = client.request("GET", PATH, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 200 and response.json() == expected
    assert len(state.queries) == 2


@pytest.mark.parametrize("failure", ["database", "foreign_child", "stale_unit", "invalid_inactive"])
def test_safe_failures_with_cors_and_new_request_recovery(http, caplog, failure):
    client, state = http
    good_rows = deepcopy(state.rows)
    if failure == "database":
        state.failure = OperationalError("private-sql-marker", {}, Exception("private-credentials-marker"))
    elif failure == "foreign_child":
        next(row for row in state.rows if row["fact_tag"] == "inventory")["restaurant_id"] = 2
    elif failure == "stale_unit":
        next(row for row in state.rows if row["fact_tag"] == "threshold")["unit"] = "private-unit-marker"
    else:
        next(row for row in state.rows if row["fact_tag"] == "inventory"
             and row["ingredient_id"] == 1)["quantity_on_hand"] = Decimal("0.00001")
    response = client.get(PATH, headers={"Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to assess inventory low stock."}
    assert response.headers["access-control-allow-origin"] == ORIGIN
    expected_class = "OperationalError" if failure == "database" else "InventoryLowStockConsistencyError"
    assert expected_class in caplog.text
    assert "private-" not in response.text + caplog.text
    assert all(not record.exc_info for record in caplog.records)
    assert state.events == ["open", "close"] and len(state.queries) == 1
    state.failure, state.rows = None, good_rows
    assert client.get(PATH).status_code == 200
    assert state.events == ["open", "close"] * 2 and len(state.queries) == 2


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_wrong_methods_do_not_access_database(http, method):
    client, state = http
    assert client.request(method, PATH).status_code == 405
    assert not state.events and not state.queries


def test_cors_preflight_and_read(http):
    client, state = http
    response = client.options(PATH, headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "content-type",
    })
    assert response.status_code == 200 and not state.events and not state.queries
    assert response.headers["access-control-allow-origin"] == ORIGIN
    response = client.get(PATH, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_openapi_read_contract_and_original_inventory_registration(http, monkeypatch):
    client, state = http
    document = client.get("/openapi.json").json()
    path = document["paths"]["/api/v1/restaurants/{restaurant_id}/inventory/low-stock"]
    assert set(path) == {"get"}
    operation = path["get"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    assert "requestBody" not in operation
    assert len(operation["parameters"]) == 1
    parameter = operation["parameters"][0]
    assert parameter["name"] == "restaurant_id" and parameter["in"] == "path" and parameter["required"]
    assert parameter["schema"]["exclusiveMinimum"] == 0
    assert parameter["schema"]["maximum"] == 2147483647
    schemas = document["components"]["schemas"]
    ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    response = schemas[ref.rsplit("/", 1)[-1]]
    assert set(response["required"]) == {"restaurant_id", "calculation_basis", "ingredients"}
    assert response["properties"]["calculation_basis"]["const"] == "saved_stock_and_configured_thresholds"
    row_ref = response["properties"]["ingredients"]["items"]["$ref"]
    row = schemas[row_ref.rsplit("/", 1)[-1]]
    assert set(row["required"]) == {
        "ingredient_id", "name", "unit", "is_active", "quantity_on_hand", "stock_updated_at",
        "threshold_quantity", "threshold_unit", "status",
    }
    assert set(row["properties"]["status"]["enum"]) == {
        "inactive", "unknown_stock", "unconfigured", "low_stock", "above_threshold",
    }
    for field in ["quantity_on_hand", "stock_updated_at", "threshold_quantity", "threshold_unit"]:
        assert {part["type"] for part in row["properties"][field]["anyOf"]} == {"string", "null"}
    original_path = "/api/v1/restaurants/{restaurant_id}/inventory"
    assert set(document["paths"][original_path]) == {"get"}
    assert not state.events and not state.queries
    calls = []

    def original_inventory_read(session, restaurant_id):
        calls.append(restaurant_id)
        return []

    monkeypatch.setattr(inventory_api, "list_restaurant_inventory", original_inventory_read)
    original = client.get("/api/v1/restaurants/1/inventory")
    assert original.status_code == 200 and original.json() == []
    assert calls == [1] and state.events == ["open", "close"] and not state.queries
