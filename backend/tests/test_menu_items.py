"""Menu-item reads against an empty, migrated, disposable PostgreSQL database."""

import os
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import create_legacy_development_app
from app.models import Base, MenuItem, Order, OrderItem, Restaurant


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


@pytest.fixture
def menu_item_api(monkeypatch):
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
                    pytest.fail("Menu-item tests require empty application tables.", pytrace=False)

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
                for model in (OrderItem, Order, MenuItem, Restaurant):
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
        # Reverse ID insertion distinguishes sorting from insertion/storage order.
        session.add_all([
            MenuItem(id=40, restaurant_id=1, name="Bowl", category="main", price=Decimal("99999999.99")),
            MenuItem(id=30, restaurant_id=2, name="Other restaurant", category="beverage", price=Decimal("1.23")),
            MenuItem(id=20, restaurant_id=1, name="  Café Bowl  ", category=" Main ", price=Decimal("12.50"), is_active=False),
            MenuItem(id=10, restaurant_id=1, name="Bowl", category="main", price=Decimal("0")),
        ])
        session.add(Order(id=1, restaurant_id=1, status="open"))
        session.flush()
        # Historical sale price deliberately differs from the current menu price.
        session.add(OrderItem(restaurant_id=1, order_id=1, menu_item_id=20, quantity=2, sale_price=Decimal("9.99")))


def test_list_scopes_sorts_preserves_text_and_history_without_writes(menu_item_api):
    client, engine, factory = menu_item_api
    populate(factory)
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Menu-item GET must not commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(factory.class_, "before_commit", unexpected_commit)
    try:
        response = client.get("/api/v1/restaurants/1/menu-items")
        other = client.get("/api/v1/restaurants/2/menu-items")
        empty = client.get("/api/v1/restaurants/3/menu-items")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(factory.class_, "before_commit", unexpected_commit)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "restaurant_id": 1, "name": "Bowl", "category": "main", "price": "0.00", "is_active": True},
        {"id": 20, "restaurant_id": 1, "name": "  Café Bowl  ", "category": " Main ", "price": "12.50", "is_active": False},
        {"id": 40, "restaurant_id": 1, "name": "Bowl", "category": "main", "price": "99999999.99", "is_active": True},
    ]
    assert other.status_code == 200
    assert other.json() == [
        {"id": 30, "restaurant_id": 2, "name": "Other restaurant", "category": "beverage", "price": "1.23", "is_active": True},
    ]
    assert empty.status_code == 200 and empty.json() == []
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    assert snapshot(engine) == before
    with engine.connect() as connection:
        assert connection.scalar(select(OrderItem.sale_price)) == Decimal("9.99")


def test_list_reads_generated_id_and_active_default(menu_item_api):
    client, engine, factory = menu_item_api
    with factory.begin() as session:
        session.add(Restaurant(id=1, name="Defaults", currency="USD", timezone="UTC"))
        session.flush()
        session.add(MenuItem(restaurant_id=1, name="Sample", category="main", price=Decimal("0.01")))
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/1/menu-items")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert type(body[0]["id"]) is int and body[0]["id"] > 0
    assert body[0]["is_active"] is True
    assert body[0]["price"] == "0.01"
    assert snapshot(engine) == before


@pytest.mark.parametrize("populated", [False, True])
def test_missing_restaurant_is_404_not_empty_list(menu_item_api, populated):
    client, engine, factory = menu_item_api
    if populated:
        populate(factory)
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/2147483647/menu-items")
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert snapshot(engine) == before


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_invalid_path_is_rejected_before_query(menu_item_api, restaurant_id):
    client, _, factory = menu_item_api

    def unexpected_query(state):
        pytest.fail("Invalid restaurant ID must be rejected before a query")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(f"/api/v1/restaurants/{restaurant_id}/menu-items")
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]


@pytest.mark.parametrize("failed_query", [1, 2])
def test_query_failure_is_sanitized_preserves_data_and_recovers(menu_item_api, failed_query, caplog):
    client, engine, factory = menu_item_api
    populate(factory)
    before = snapshot(engine)
    calls = 0

    def fail(state):
        nonlocal calls
        calls += 1
        if calls == failed_query:
            raise SQLAlchemyError("private-menu-item-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get("/api/v1/restaurants/1/menu-items")
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list menu items."}
    assert "private-menu-item-error-marker" not in caplog.text
    assert "SQLAlchemyError" in caplog.text
    assert snapshot(engine) == before
    recovered = client.get("/api/v1/restaurants/1/menu-items")
    assert recovered.status_code == 200 and len(recovered.json()) == 3


def test_openapi_exposes_menu_item_read_contract_without_database():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants/{restaurant_id}/menu-items"]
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
    assert set(item["required"]) == {"id", "restaurant_id", "name", "category", "price", "is_active"}
    assert item["properties"]["price"]["type"] == "string"
    assert item["properties"]["is_active"]["type"] == "boolean"
