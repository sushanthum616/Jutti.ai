"""Expense reads against an empty, migrated, disposable PostgreSQL database."""

import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import create_legacy_development_app
from app.models import Base, Expense, Ingredient, Inventory, Restaurant, User


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


@pytest.fixture
def expense_api(monkeypatch):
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
                    pytest.fail("Expense tests require empty application tables.", pytrace=False)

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
                for model in (Expense, Inventory, Ingredient, User, Restaurant):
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
        ])
        session.flush()
        session.add(Inventory(restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("5.2500")))
        stamp = datetime(2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45)))
        # Reverse IDs and different dates ensure ordering is by ID, not date.
        session.add_all([
            Expense(id=40, restaurant_id=1, category="Rent", amount=Decimal("9999999999.99"), incurred_on=date(2026, 1, 1), description="Annual rent", recorded_by_user_id=None, created_at=stamp),
            Expense(id=30, restaurant_id=2, category="Utilities", amount=Decimal("25.50"), incurred_on=date(2026, 1, 15), description="Other bill", recorded_by_user_id=20, created_at=stamp),
            Expense(id=20, restaurant_id=1, category="  Utilities  ", amount=Decimal("125.50"), incurred_on=date(2026, 1, 16), description=" Café bill ", recorded_by_user_id=10, created_at=stamp),
            Expense(id=10, restaurant_id=1, category="Maintenance", amount=Decimal("0.01"), incurred_on=date(2026, 1, 20), description="Adjustment", recorded_by_user_id=None, created_at=stamp),
        ])


def test_list_scopes_sorts_preserves_dates_money_and_reads_only(expense_api):
    client, engine, factory = expense_api
    populate(factory)
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Expense GET must not commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(factory.class_, "before_commit", unexpected_commit)
    try:
        response = client.get("/api/v1/restaurants/1/expenses")
        other = client.get("/api/v1/restaurants/2/expenses")
        empty = client.get("/api/v1/restaurants/3/expenses")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(factory.class_, "before_commit", unexpected_commit)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "restaurant_id": 1, "category": "Maintenance", "amount": "0.01", "incurred_on": "2026-01-20", "description": "Adjustment", "recorded_by_user_id": None, "created_at": "2026-01-15T18:30:00Z"},
        {"id": 20, "restaurant_id": 1, "category": "  Utilities  ", "amount": "125.50", "incurred_on": "2026-01-16", "description": " Café bill ", "recorded_by_user_id": 10, "created_at": "2026-01-15T18:30:00Z"},
        {"id": 40, "restaurant_id": 1, "category": "Rent", "amount": "9999999999.99", "incurred_on": "2026-01-01", "description": "Annual rent", "recorded_by_user_id": None, "created_at": "2026-01-15T18:30:00Z"},
    ]
    assert other.status_code == 200
    assert other.json() == [
        {"id": 30, "restaurant_id": 2, "category": "Utilities", "amount": "25.50", "incurred_on": "2026-01-15", "description": "Other bill", "recorded_by_user_id": 20, "created_at": "2026-01-15T18:30:00Z"},
    ]
    assert empty.status_code == 200 and empty.json() == []
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    # Includes inventory balances, unrelated tables, and sequence values.
    assert snapshot(engine) == before


def test_list_reads_generated_id_timestamp_and_null_recorder(expense_api):
    client, engine, factory = expense_api
    with factory.begin() as session:
        session.add(Restaurant(id=1, name="Defaults", currency="USD", timezone="UTC"))
        session.flush()
        row = Expense(restaurant_id=1, category="Rent", amount=Decimal("1.20"), incurred_on=date(2026, 1, 1), description="Monthly rent")
        session.add(row)
        session.flush()
        expected_id = row.id
        expected_stamp = row.created_at.astimezone(timezone.utc)
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/1/expenses")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == expected_id and expected_id > 0
    assert body[0]["recorded_by_user_id"] is None
    assert body[0]["amount"] == "1.20"
    assert body[0]["incurred_on"] == "2026-01-01"
    assert body[0]["created_at"].endswith("Z")
    assert datetime.fromisoformat(body[0]["created_at"]) == expected_stamp
    assert snapshot(engine) == before


@pytest.mark.parametrize("populated", [False, True])
def test_missing_restaurant_is_404_not_empty_list(expense_api, populated):
    client, engine, factory = expense_api
    if populated:
        populate(factory)
    before = snapshot(engine)
    response = client.get("/api/v1/restaurants/2147483647/expenses")
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    assert snapshot(engine) == before


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_invalid_path_is_rejected_before_query(expense_api, restaurant_id):
    client, _, factory = expense_api

    def unexpected_query(state):
        pytest.fail("Invalid restaurant ID must be rejected before a query")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(f"/api/v1/restaurants/{restaurant_id}/expenses")
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]


@pytest.mark.parametrize("failed_query", [1, 2])
def test_query_failure_is_sanitized_preserves_data_and_recovers(expense_api, failed_query, caplog):
    client, engine, factory = expense_api
    populate(factory)
    before = snapshot(engine)
    calls = 0

    def fail(state):
        nonlocal calls
        calls += 1
        if calls == failed_query:
            raise SQLAlchemyError("private-expense-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get("/api/v1/restaurants/1/expenses")
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list expenses."}
    assert "private-expense-error-marker" not in caplog.text
    assert "SQLAlchemyError" in caplog.text
    assert snapshot(engine) == before
    recovered = client.get("/api/v1/restaurants/1/expenses")
    assert recovered.status_code == 200 and len(recovered.json()) == 3


def test_openapi_exposes_expense_read_contract_without_database():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants/{restaurant_id}/expenses"]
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
        "id", "restaurant_id", "category", "amount", "incurred_on",
        "description", "recorded_by_user_id", "created_at",
    }
    assert item["properties"]["amount"]["type"] == "string"
    assert item["properties"]["incurred_on"]["format"] == "date"
    assert item["properties"]["created_at"]["format"] == "date-time"


@pytest.fixture
def expense_client_without_database():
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
def test_empty_and_missing_responses_without_database(expense_client_without_database, monkeypatch, result, status, body):
    from app.api import expenses

    monkeypatch.setattr(expenses, "list_restaurant_expenses", lambda session, restaurant_id: result)
    response = expense_client_without_database.get("/api/v1/restaurants/1/expenses")
    assert response.status_code == status
    assert response.json() == body


def test_database_error_response_without_database(expense_client_without_database, monkeypatch, caplog):
    from app.api import expenses

    def fail(session, restaurant_id):
        raise SQLAlchemyError("private-expense-error-marker")

    monkeypatch.setattr(expenses, "list_restaurant_expenses", fail)
    response = expense_client_without_database.get("/api/v1/restaurants/1/expenses")
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list expenses."}
    assert "private-expense-error-marker" not in caplog.text
    assert "SQLAlchemyError" in caplog.text


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648"])
def test_invalid_id_does_not_call_service_without_database(expense_client_without_database, monkeypatch, restaurant_id):
    from app.api import expenses

    def unexpected_call(*args):
        pytest.fail("Invalid path must not call the expense service")

    monkeypatch.setattr(expenses, "list_restaurant_expenses", unexpected_call)
    response = expense_client_without_database.get(f"/api/v1/restaurants/{restaurant_id}/expenses")
    assert response.status_code == 422


def test_missing_restaurant_short_circuits_expense_query_without_database(monkeypatch):
    from app.services import expenses

    monkeypatch.setattr(expenses, "get_restaurant_by_id", lambda session, restaurant_id: None)

    def unexpected_call(*args):
        pytest.fail("Missing restaurant must not query expenses")

    monkeypatch.setattr(expenses, "get_expenses_for_restaurant", unexpected_call)
    assert expenses.list_restaurant_expenses(object(), 1) is None
