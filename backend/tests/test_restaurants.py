"""Restaurant endpoint integration tests against an empty migrated scratch DB."""

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import app
from app.models import Base, Restaurant


@pytest.fixture
def restaurant_api(monkeypatch):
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
                    pytest.fail("Restaurant tests require empty application tables.", pytrace=False)

        # Use the real dependency lifecycle with a factory bound only to this DB.
        from app.core import database

        class TestSession(Session):
            pass

        factory = sessionmaker(bind=engine, class_=TestSession, autoflush=False)
        monkeypatch.setattr(database, "SessionLocal", factory)
        try:
            with TestClient(app) as client:
                yield client, engine, factory
        finally:
            # This scratch database was checked empty before the test; only this
            # endpoint's test records can exist, and no development DB is allowed.
            with engine.begin() as connection:
                connection.execute(delete(Restaurant))
    finally:
        engine.dispose()


def test_create_restaurant_commits_and_returns_generated_fields(restaurant_api):
    client, engine, _ = restaurant_api
    before = datetime.now(timezone.utc)
    response = client.post("/api/v1/restaurants", json={
        "name": "  Test Cafe  ", "currency": "USD", "timezone": "America/Los_Angeles",
    })
    after = datetime.now(timezone.utc)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "name", "currency", "timezone", "created_at"}
    assert type(body["id"]) is int and body["id"] > 0
    assert body["name"] == "Test Cafe"
    assert body["currency"] == "USD"
    assert body["timezone"] == "America/Los_Angeles"
    assert body["created_at"].endswith("Z")
    timestamp = datetime.fromisoformat(body["created_at"])
    assert before <= timestamp <= after
    listed = client.get("/api/v1/restaurants")
    assert listed.status_code == 200
    assert listed.json() == [body]
    # An independent connection proves the request committed, rather than merely flushed.
    with Session(engine) as session:
        saved = session.get(Restaurant, body["id"])
        assert saved is not None
        assert saved.name == body["name"]
        assert saved.currency == body["currency"]
        assert saved.timezone == body["timezone"]
        assert saved.created_at == timestamp
        assert session.scalar(select(func.count()).select_from(Restaurant)) == 1


@pytest.mark.parametrize("payload", [
    {},
    {"name": " ", "currency": "USD", "timezone": "UTC"},
    {"name": "x" * 151, "currency": "USD", "timezone": "UTC"},
    {"name": "Cafe", "currency": "usd", "timezone": "UTC"},
    {"name": "Cafe", "currency": "USD", "timezone": "Invalid/Zone"},
    {"name": None, "currency": "USD", "timezone": "UTC"},
    {"name": "Cafe", "currency": "USD", "timezone": "UTC", "id": 99},
    {"name": "Cafe", "currency": "USD", "timezone": "UTC", "created_at": "2026-01-01T00:00:00Z"},
])
def test_invalid_request_does_not_insert(restaurant_api, payload):
    client, engine, _ = restaurant_api
    response = client.post("/api/v1/restaurants", json=payload)
    assert response.status_code == 422
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Restaurant)) == 0


@pytest.mark.parametrize("failure_event", ["before_flush", "before_commit"])
def test_database_failure_is_sanitized_and_rolled_back(restaurant_api, failure_event, caplog):
    client, engine, factory = restaurant_api

    def fail(*args):
        raise SQLAlchemyError("private-database-error-marker")

    event.listen(factory.class_, failure_event, fail)
    try:
        response = client.post("/api/v1/restaurants", json={
            "name": "Failed write", "currency": "USD", "timezone": "UTC",
        })
    finally:
        event.remove(factory.class_, failure_event, fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to create restaurant."}
    assert "private-database-error-marker" not in caplog.text
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Restaurant)) == 0
    # A later request must still succeed after the failed session is closed.
    response = client.post("/api/v1/restaurants", json={
        "name": "Recovered write", "currency": "USD", "timezone": "UTC",
    })
    assert response.status_code == 201


def test_openapi_registers_create_and_list_restaurant_operations():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants"]
    assert set(route) == {"post", "get"}
    assert "200" in route["get"]["responses"]
    assert route["get"]["responses"]["200"]["content"]["application/json"]["schema"]["type"] == "array"
    assert "201" in route["post"]["responses"]
    assert "422" in route["post"]["responses"]
    assert "/health" in schema["paths"]


def test_list_restaurants_returns_empty_array(restaurant_api):
    client, _, _ = restaurant_api
    response = client.get("/api/v1/restaurants")
    assert response.status_code == 200
    assert response.json() == []


def test_list_restaurants_orders_by_id_without_writing(restaurant_api):
    client, engine, factory = restaurant_api
    timestamp = datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc)
    with factory.begin() as session:
        # Reverse insertion order to distinguish ID ordering from storage order.
        session.add_all([
            Restaurant(id=20, name="First inserted", currency="NPR", timezone="Asia/Kathmandu", created_at=timestamp),
            Restaurant(id=10, name="Second inserted", currency="USD", timezone="UTC", created_at=timestamp),
        ])
    with engine.connect() as connection:
        before = list(connection.execute(select(Restaurant.__table__).order_by(Restaurant.id)).tuples())

    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = client.get("/api/v1/restaurants")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "name": "Second inserted", "currency": "USD", "timezone": "UTC", "created_at": "2026-01-15T18:30:00Z"},
        {"id": 20, "name": "First inserted", "currency": "NPR", "timezone": "Asia/Kathmandu", "created_at": "2026-01-15T18:30:00Z"},
    ]
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    with engine.connect() as connection:
        after = list(connection.execute(select(Restaurant.__table__).order_by(Restaurant.id)).tuples())
    assert after == before


def test_list_failure_returns_sanitized_error_instead_of_empty_list(restaurant_api, caplog):
    client, _, factory = restaurant_api

    def fail(state):
        raise SQLAlchemyError("private-query-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get("/api/v1/restaurants")
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list restaurants."}
    assert "private-query-error-marker" not in caplog.text
    assert client.get("/api/v1/restaurants").json() == []
