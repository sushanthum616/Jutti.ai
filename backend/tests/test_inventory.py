"""Inventory reads against an empty, migrated, disposable PostgreSQL database."""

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
from app.models import Base, Ingredient, Inventory, Restaurant


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


@pytest.fixture
def inventory_api(monkeypatch):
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
                    pytest.fail("Inventory tests require empty application tables.", pytrace=False)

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
                for model in (Inventory, Ingredient, Restaurant):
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
    stamp = datetime(2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45)))
    with factory.begin() as session:
        session.add_all([
            Restaurant(id=i, name=f"Restaurant {i}", currency="USD", timezone="UTC")
            for i in (1, 2, 3)
        ])
        session.flush()
        session.add_all([
            Ingredient(id=1, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0.0030")),
            Ingredient(id=2, restaurant_id=1, name="Inactive", unit="grams", unit_cost=Decimal("1"), is_active=False),
            Ingredient(id=3, restaurant_id=2, name="Other stock", unit="pieces", unit_cost=Decimal("2")),
            Ingredient(id=4, restaurant_id=1, name="No balance yet", unit="grams", unit_cost=Decimal("0")),
        ])
        session.flush()
        # Reverse ID insertion distinguishes explicit sorting from storage order.
        session.add_all([
            Inventory(id=30, restaurant_id=2, ingredient_id=3, quantity_on_hand=Decimal("1.2345"), updated_at=stamp),
            Inventory(id=20, restaurant_id=1, ingredient_id=2, quantity_on_hand=Decimal("99999999.9999"), updated_at=stamp),
            Inventory(id=10, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("0"), updated_at=stamp),
        ])


def test_list_scopes_sorts_and_preserves_all_records(inventory_api):
    client, engine, factory = inventory_api
    populate(factory)
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Inventory GET must not commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(factory.class_, "before_commit", unexpected_commit)
    try:
        response = client.get("/api/v1/restaurants/1/inventory")
        other = client.get("/api/v1/restaurants/2/inventory")
        empty = client.get("/api/v1/restaurants/3/inventory")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(factory.class_, "before_commit", unexpected_commit)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "restaurant_id": 1, "ingredient_id": 1, "quantity_on_hand": "0.0000", "updated_at": "2026-01-15T18:30:00Z"},
        {"id": 20, "restaurant_id": 1, "ingredient_id": 2, "quantity_on_hand": "99999999.9999", "updated_at": "2026-01-15T18:30:00Z"},
    ]
    assert other.status_code == 200
    assert other.json() == [
        {"id": 30, "restaurant_id": 2, "ingredient_id": 3, "quantity_on_hand": "1.2345", "updated_at": "2026-01-15T18:30:00Z"},
    ]
    assert empty.status_code == 200 and empty.json() == []
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    assert snapshot(engine) == before


def test_list_reads_database_generated_defaults(inventory_api):
    client, engine, factory = inventory_api
    before = datetime.now(timezone.utc)
    with factory.begin() as session:
        session.add(Restaurant(id=1, name="Defaults", currency="USD", timezone="UTC"))
        session.flush()
        session.add(Ingredient(id=1, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0")))
        session.flush()
        session.add(Inventory(restaurant_id=1, ingredient_id=1))
    after = datetime.now(timezone.utc)
    saved = snapshot(engine)
    response = client.get("/api/v1/restaurants/1/inventory")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["quantity_on_hand"] == "0.0000"
    assert body[0]["updated_at"].endswith("Z")
    assert before <= datetime.fromisoformat(body[0]["updated_at"]) <= after
    assert snapshot(engine) == saved


@pytest.mark.parametrize("populated", [False, True])
def test_missing_restaurant_is_404_not_empty_list(inventory_api, populated):
    client, engine, factory = inventory_api
    if populated:
        populate(factory)
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/2147483647/inventory")
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert snapshot(engine) == before


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_invalid_path_is_rejected_before_query(inventory_api, restaurant_id):
    client, _, factory = inventory_api

    def unexpected_query(state):
        pytest.fail("Invalid restaurant ID must be rejected before a query")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(f"/api/v1/restaurants/{restaurant_id}/inventory")
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]


@pytest.mark.parametrize("failed_query", [1, 2])
def test_query_failure_is_sanitized_preserves_data_and_recovers(inventory_api, failed_query, caplog):
    client, engine, factory = inventory_api
    populate(factory)
    before = snapshot(engine)
    calls = 0

    def fail(state):
        nonlocal calls
        calls += 1
        if calls == failed_query:
            raise SQLAlchemyError("private-inventory-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get("/api/v1/restaurants/1/inventory")
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list inventory."}
    assert "private-inventory-error-marker" not in caplog.text
    assert "SQLAlchemyError" in caplog.text
    assert snapshot(engine) == before
    recovered = client.get("/api/v1/restaurants/1/inventory")
    assert recovered.status_code == 200 and len(recovered.json()) == 2


def test_openapi_exposes_inventory_read_contract_without_database():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants/{restaurant_id}/inventory"]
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
    assert item["properties"]["quantity_on_hand"]["type"] == "string"
    assert item["properties"]["updated_at"]["format"] == "date-time"
