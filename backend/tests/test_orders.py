"""Order reads against an empty, migrated, disposable PostgreSQL database."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import create_legacy_development_app
from app.models import Base, Ingredient, Inventory, MenuItem, Order, OrderItem, Restaurant, User


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


@pytest.fixture
def order_api(monkeypatch):
    database_url = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Requires an empty, migrated local PostgreSQL test database.")
    url = make_url(database_url)
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")
    ):
        pytest.fail("Refusing to test outside a local restropilot_seed_test_* database.", pytrace=False)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            for table in Base.metadata.sorted_tables:
                if connection.scalar(select(func.count()).select_from(table)):
                    pytest.fail("Order tests require empty application tables.", pytrace=False)

        from app.core import database

        class TestSession(Session):
            pass

        factory = sessionmaker(bind=engine, class_=TestSession, autoflush=False)
        monkeypatch.setattr(database, "SessionLocal", factory)
        try:
            with TestClient(app) as client:
                yield client, engine, factory
        finally:
            # Only our fixture's records in the verified empty scratch DB.
            with engine.begin() as connection:
                for model in (OrderItem, Order, MenuItem, Inventory, Ingredient, User, Restaurant):
                    connection.execute(delete(model))
    finally:
        engine.dispose()


def snapshot(engine):
    with engine.connect() as connection:
        rows = {
            table.name: list(connection.execute(select(table).order_by(table.c.id)).tuples())
            for table in Base.metadata.sorted_tables
        }
        sequences = list(connection.execute(text(
            "SELECT sequencename, last_value FROM pg_sequences "
            "WHERE schemaname = 'public' ORDER BY sequencename"
        )).tuples())
        return rows, sequences


def populate(factory):
    with factory.begin() as session:
        session.add_all([
            Restaurant(id=i, name=f"Restaurant {i}", currency="USD", timezone="UTC")
            for i in (1, 2, 3)
        ])
        session.flush()
        session.add_all([
            User(id=10, restaurant_id=1, name="Recorder", email="recorder@example.test", role="manager", is_active=False),
            User(id=20, restaurant_id=2, name="Other recorder", email="other@example.test", role="manager"),
            Ingredient(id=1, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0.0030")),
            MenuItem(id=11, restaurant_id=1, name="Bowl", category="Main", price=Decimal("12.00")),
            MenuItem(id=21, restaurant_id=2, name="Other bowl", category="Main", price=Decimal("15.00")),
        ])
        session.flush()
        session.add(Inventory(restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("5.2500")))
        stamp = datetime(2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45)))
        completed = datetime(2026, 1, 15, 11, 0, 0, 123456, tzinfo=timezone(timedelta(hours=-8)))
        # IDs deliberately differ from insertion and creation-time ordering.
        session.add_all([
            Order(id=40, restaurant_id=1, status="cancelled", created_at=stamp - timedelta(days=1), completed_at=None, recorded_by_user_id=None),
            Order(id=30, restaurant_id=2, status="completed", created_at=stamp, completed_at=completed, recorded_by_user_id=20),
            Order(id=20, restaurant_id=1, status="completed", created_at=stamp, completed_at=completed, recorded_by_user_id=10),
            Order(id=10, restaurant_id=1, status="open", created_at=stamp + timedelta(days=1), completed_at=None, recorded_by_user_id=None),
        ])
        session.flush()
        session.add_all([
            OrderItem(restaurant_id=1, order_id=10, menu_item_id=11, quantity=1, sale_price=Decimal("11.50")),
            OrderItem(restaurant_id=1, order_id=20, menu_item_id=11, quantity=2, sale_price=Decimal("10.25")),
            OrderItem(restaurant_id=1, order_id=20, menu_item_id=11, quantity=1, sale_price=Decimal("0.00")),
            OrderItem(restaurant_id=2, order_id=30, menu_item_id=21, quantity=1, sale_price=Decimal("14.50")),
            OrderItem(restaurant_id=1, order_id=40, menu_item_id=11, quantity=1, sale_price=Decimal("11.50")),
        ])


def test_list_scopes_sorts_all_statuses_and_reads_only(order_api):
    client, engine, factory = order_api
    populate(factory)
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Order GET must not commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(factory.class_, "before_commit", unexpected_commit)
    try:
        response = client.get("/api/v1/restaurants/1/orders")
        other = client.get("/api/v1/restaurants/2/orders")
        empty = client.get("/api/v1/restaurants/3/orders")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(factory.class_, "before_commit", unexpected_commit)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "restaurant_id": 1, "status": "open", "created_at": "2026-01-16T18:30:00Z", "completed_at": None, "recorded_by_user_id": None},
        {"id": 20, "restaurant_id": 1, "status": "completed", "created_at": "2026-01-15T18:30:00Z", "completed_at": "2026-01-15T19:00:00.123456Z", "recorded_by_user_id": 10},
        {"id": 40, "restaurant_id": 1, "status": "cancelled", "created_at": "2026-01-14T18:30:00Z", "completed_at": None, "recorded_by_user_id": None},
    ]
    assert other.status_code == 200
    assert other.json() == [
        {"id": 30, "restaurant_id": 2, "status": "completed", "created_at": "2026-01-15T18:30:00Z", "completed_at": "2026-01-15T19:00:00.123456Z", "recorded_by_user_id": 20},
    ]
    assert empty.status_code == 200 and empty.json() == []
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    # Includes historical item quantities/prices, inventory, all other rows and sequences.
    assert snapshot(engine) == before


def test_list_reads_generated_id_status_timestamp_and_nullable_defaults(order_api):
    client, engine, factory = order_api
    with factory.begin() as session:
        session.add(Restaurant(id=1, name="Defaults", currency="USD", timezone="UTC"))
        session.flush()
        session.add(MenuItem(id=1, restaurant_id=1, name="Bowl", category="Main", price=Decimal("12.00")))
        row = Order(restaurant_id=1)
        session.add(row)
        session.flush()
        expected_id = row.id
        expected_stamp = row.created_at.astimezone(timezone.utc)
        session.add(OrderItem(restaurant_id=1, order_id=row.id, menu_item_id=1, quantity=1, sale_price=Decimal("11.50")))
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/1/orders")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == expected_id and expected_id > 0
    assert body[0]["status"] == "open"
    assert body[0]["completed_at"] is None
    assert body[0]["recorded_by_user_id"] is None
    assert body[0]["created_at"].endswith("Z")
    assert datetime.fromisoformat(body[0]["created_at"]) == expected_stamp
    assert snapshot(engine) == before


@pytest.mark.parametrize("populated", [False, True])
def test_missing_restaurant_is_404_not_empty_list(order_api, populated):
    client, engine, factory = order_api
    if populated:
        populate(factory)
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/2147483647/orders")
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert snapshot(engine) == before


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_invalid_path_is_rejected_before_query(order_api, restaurant_id):
    client, _, factory = order_api

    def unexpected_query(state):
        pytest.fail("Invalid restaurant ID must be rejected before a query")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(f"/api/v1/restaurants/{restaurant_id}/orders")
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]


@pytest.mark.parametrize("failed_query", [1, 2])
def test_query_failure_is_sanitized_preserves_data_and_recovers(order_api, failed_query, caplog):
    client, engine, factory = order_api
    populate(factory)
    before = snapshot(engine)
    calls = 0

    def fail(state):
        nonlocal calls
        calls += 1
        if calls == failed_query:
            raise SQLAlchemyError("private-order-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get("/api/v1/restaurants/1/orders")
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list orders."}
    assert "private-order-error-marker" not in caplog.text
    assert "SQLAlchemyError" in caplog.text
    assert snapshot(engine) == before
    recovered = client.get("/api/v1/restaurants/1/orders")
    assert recovered.status_code == 200 and len(recovered.json()) == 3


def test_openapi_exposes_order_read_contract_without_database():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants/{restaurant_id}/orders"]
    assert set(route) == {"get"}
    operation = route["get"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    parameter = operation["parameters"][0]
    assert parameter["name"] == "restaurant_id" and parameter["in"] == "path"
    assert parameter["schema"]["exclusiveMinimum"] == 0
    assert parameter["schema"]["maximum"] == 2147483647
    response = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response["type"] == "array"
    item = schema["components"]["schemas"][response["items"]["$ref"].rsplit("/", 1)[1]]
    assert set(item["required"]) == {
        "id", "restaurant_id", "status", "created_at", "completed_at", "recorded_by_user_id",
    }
    assert item["properties"]["status"]["enum"] == ["open", "completed", "cancelled"]
    assert item["properties"]["created_at"]["format"] == "date-time"
    assert {option["type"] for option in item["properties"]["completed_at"]["anyOf"]} == {"string", "null"}
    assert {option["type"] for option in item["properties"]["recorded_by_user_id"]["anyOf"]} == {"integer", "null"}


@pytest.fixture
def order_client_without_database():
    from app.api.dependencies import get_db
    from app.core.config import CorsSettings
    from app.main import create_legacy_development_app

    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[]))
    application.dependency_overrides[get_db] = lambda: object()
    with TestClient(application) as client:
        yield client


@pytest.mark.parametrize(("result", "status", "body"), [
    (None, 404, {"detail": "Restaurant not found."}),
    ([], 200, []),
])
def test_empty_and_missing_responses_without_database(order_client_without_database, monkeypatch, result, status, body):
    from app.api import orders

    monkeypatch.setattr(orders, "list_restaurant_orders", lambda session, restaurant_id: result)
    response = order_client_without_database.get("/api/v1/restaurants/1/orders")
    assert response.status_code == status
    assert response.json() == body


def test_database_error_response_without_database(order_client_without_database, monkeypatch, caplog):
    from app.api import orders

    def fail(session, restaurant_id):
        raise SQLAlchemyError("private-order-error-marker")

    monkeypatch.setattr(orders, "list_restaurant_orders", fail)
    response = order_client_without_database.get("/api/v1/restaurants/1/orders")
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list orders."}
    assert "private-order-error-marker" not in caplog.text
    assert "SQLAlchemyError" in caplog.text


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648"])
def test_invalid_id_does_not_call_service_without_database(order_client_without_database, monkeypatch, restaurant_id):
    from app.api import orders

    def unexpected_call(*args):
        pytest.fail("Invalid path must not call the order service")

    monkeypatch.setattr(orders, "list_restaurant_orders", unexpected_call)
    response = order_client_without_database.get(f"/api/v1/restaurants/{restaurant_id}/orders")
    assert response.status_code == 422


def test_missing_restaurant_short_circuits_order_query_without_database(monkeypatch):
    from app.services import orders

    monkeypatch.setattr(orders, "get_restaurant_by_id", lambda session, restaurant_id: None)

    def unexpected_call(*args):
        pytest.fail("Missing restaurant must not query orders")

    monkeypatch.setattr(orders, "get_orders_for_restaurant", unexpected_call)
    assert orders.list_restaurant_orders(object(), 1) is None


def test_service_serializes_real_orm_record_without_database(order_client_without_database, monkeypatch):
    from app.services import orders

    calls = []
    local_stamp = datetime(2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45)))
    row = Order(id=1, restaurant_id=2, status="open", created_at=local_stamp, completed_at=None, recorded_by_user_id=None)

    def parent(session, restaurant_id):
        calls.append(("parent", restaurant_id))
        return Restaurant(id=restaurant_id)

    def records(session, restaurant_id):
        calls.append(("orders", restaurant_id))
        return [row]

    monkeypatch.setattr(orders, "get_restaurant_by_id", parent)
    monkeypatch.setattr(orders, "get_orders_for_restaurant", records)
    response = order_client_without_database.get("/api/v1/restaurants/2/orders")
    assert response.status_code == 200
    assert response.json() == [{
        "id": 1, "restaurant_id": 2, "status": "open",
        "created_at": "2026-01-15T18:30:00Z", "completed_at": None, "recorded_by_user_id": None,
    }]
    assert calls == [("parent", 2), ("orders", 2)]
    assert row.created_at is local_stamp
