"""Restaurant endpoint integration tests against an empty migrated scratch DB."""

import os
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import create_legacy_development_app
from app.models import Base, Expense, Ingredient, MenuItem, Order, Restaurant, User


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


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


def test_openapi_registers_implemented_restaurant_operations():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants"]
    assert set(route) == {"post", "get"}
    assert "200" in route["get"]["responses"]
    assert route["get"]["responses"]["200"]["content"]["application/json"]["schema"]["type"] == "array"
    assert "201" in route["post"]["responses"]
    assert "422" in route["post"]["responses"]
    detail = schema["paths"]["/api/v1/restaurants/{restaurant_id}"]["get"]
    assert {"200", "404", "422"} <= set(detail["responses"])
    parameter = detail["parameters"][0]
    assert parameter["name"] == "restaurant_id" and parameter["in"] == "path"
    assert parameter["schema"]["exclusiveMinimum"] == 0
    assert parameter["schema"]["maximum"] == 2147483647
    patch = schema["paths"]["/api/v1/restaurants/{restaurant_id}"]["patch"]
    assert {"200", "404", "422"} <= set(patch["responses"])
    assert patch["requestBody"]["required"] is True
    removal = schema["paths"]["/api/v1/restaurants/{restaurant_id}"]["delete"]
    assert {"204", "404", "409", "422"} <= set(removal["responses"])
    assert "content" not in removal["responses"]["204"]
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


def test_get_restaurant_returns_requested_record_without_writing(restaurant_api):
    client, engine, _ = restaurant_api
    saved = []
    for name in ("First restaurant", "Requested restaurant"):
        response = client.post("/api/v1/restaurants", json={
            "name": name, "currency": "NPR", "timezone": "Asia/Kathmandu",
        })
        assert response.status_code == 201
        saved.append(response.json())
    with engine.connect() as connection:
        before = list(connection.execute(select(Restaurant.__table__).order_by(Restaurant.id)).tuples())
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = client.get(f"/api/v1/restaurants/{saved[1]['id']}")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert response.status_code == 200
    assert response.json() == saved[1]
    assert response.json()["created_at"].endswith("Z")
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    with engine.connect() as connection:
        after = list(connection.execute(select(Restaurant.__table__).order_by(Restaurant.id)).tuples())
    assert after == before


@pytest.mark.parametrize("has_existing_restaurant", [False, True])
def test_get_missing_restaurant_returns_404(restaurant_api, has_existing_restaurant):
    client, engine, _ = restaurant_api
    if has_existing_restaurant:
        assert client.post("/api/v1/restaurants", json={
            "name": "Existing restaurant", "currency": "USD", "timezone": "UTC",
        }).status_code == 201
    # The largest supported ID is valid input and not generated in this fixture.
    response = client.get("/api/v1/restaurants/2147483647")
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Restaurant)) == int(has_existing_restaurant)


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_get_invalid_restaurant_id_returns_422_without_query(restaurant_api, restaurant_id):
    client, _, factory = restaurant_api

    def unexpected_query(state):
        pytest.fail("Invalid path parameter must be rejected before querying.")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(f"/api/v1/restaurants/{restaurant_id}")
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "restaurant_id"]


def test_get_restaurant_database_failure_is_not_a_404(restaurant_api, caplog):
    client, _, factory = restaurant_api

    def fail(state):
        raise SQLAlchemyError("private-lookup-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get("/api/v1/restaurants/1")
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to retrieve restaurant."}
    assert "private-lookup-error-marker" not in caplog.text
    assert client.get("/api/v1/restaurants/1").status_code == 404


@pytest.mark.parametrize("changes", [
    {"name": "  Renamed Cafe  "}, {"currency": "NPR"}, {"timezone": "Asia/Kathmandu"},
    {"name": "All changed", "currency": "EUR", "timezone": "Europe/Paris"},
])
def test_patch_commits_only_requested_fields(restaurant_api, changes):
    client, engine, _ = restaurant_api
    original = client.post("/api/v1/restaurants", json={
        "name": "Original", "currency": "USD", "timezone": "UTC",
    }).json()
    other = client.post("/api/v1/restaurants", json={
        "name": "Unrelated", "currency": "USD", "timezone": "UTC",
    }).json()
    response = client.patch(f"/api/v1/restaurants/{original['id']}", json=changes)
    expected = {**original, **{field: value.strip() for field, value in changes.items()}}
    assert response.status_code == 200
    assert response.json() == expected
    with Session(engine) as session:
        saved = session.get(Restaurant, original["id"])
        assert saved.name == expected["name"]
        assert saved.currency == expected["currency"]
        assert saved.timezone == expected["timezone"]
        assert saved.created_at == datetime.fromisoformat(original["created_at"])
        assert session.scalar(select(func.count()).select_from(Restaurant)) == 2
    assert client.get(f"/api/v1/restaurants/{other['id']}").json() == other
    assert client.get(f"/api/v1/restaurants/{original['id']}").json() == expected
    # Repeating an already-applied update is successful and preserves the record.
    assert client.patch(f"/api/v1/restaurants/{original['id']}", json=changes).json() == expected


@pytest.mark.parametrize("changes", [
    {}, {"name": None}, {"currency": None}, {"timezone": None},
    {"name": " "}, {"name": "Valid", "currency": "usd"},
    {"timezone": "Invalid/Zone"}, {"name": "Valid", "id": 99},
    {"created_at": "2026-01-01T00:00:00Z"},
])
def test_invalid_patch_preserves_original_record(restaurant_api, changes):
    client, _, _ = restaurant_api
    original = client.post("/api/v1/restaurants", json={
        "name": "Original", "currency": "USD", "timezone": "UTC",
    }).json()
    response = client.patch(f"/api/v1/restaurants/{original['id']}", json=changes)
    assert response.status_code == 422
    assert client.get(f"/api/v1/restaurants/{original['id']}").json() == original


def test_patch_missing_restaurant_does_not_create_one(restaurant_api):
    client, engine, _ = restaurant_api
    response = client.patch("/api/v1/restaurants/2147483647", json={"name": "Missing"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Restaurant)) == 0


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648"])
def test_patch_invalid_id_is_rejected_before_query(restaurant_api, restaurant_id):
    client, _, factory = restaurant_api

    def unexpected_query(state):
        pytest.fail("Invalid update ID must not query the database")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.patch(f"/api/v1/restaurants/{restaurant_id}", json={"name": "Cafe"})
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422


@pytest.mark.parametrize("failure_event", ["do_orm_execute", "before_flush", "before_commit"])
def test_patch_failure_rolls_back_and_sanitizes_error(restaurant_api, failure_event, caplog):
    client, _, factory = restaurant_api
    original = client.post("/api/v1/restaurants", json={
        "name": "Original", "currency": "USD", "timezone": "UTC",
    }).json()

    def fail(*args):
        raise SQLAlchemyError("private-update-error-marker")

    event.listen(factory.class_, failure_event, fail)
    try:
        response = client.patch(f"/api/v1/restaurants/{original['id']}", json={
            "name": "Must roll back", "currency": "EUR",
        })
    finally:
        event.remove(factory.class_, failure_event, fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to update restaurant."}
    assert "private-update-error-marker" not in caplog.text
    assert client.get(f"/api/v1/restaurants/{original['id']}").json() == original
    recovered = client.patch(f"/api/v1/restaurants/{original['id']}", json={"name": "Recovered"})
    assert recovered.status_code == 200
    assert recovered.json() == {**original, "name": "Recovered"}


def test_restaurant_crud_flow_commits_delete_and_preserves_other_restaurant(restaurant_api):
    client, engine, _ = restaurant_api
    created = client.post("/api/v1/restaurants", json={
        "name": "CRUD restaurant", "currency": "USD", "timezone": "UTC",
    })
    assert created.status_code == 201
    original = created.json()
    other = client.post("/api/v1/restaurants", json={
        "name": "Keep me", "currency": "USD", "timezone": "UTC",
    }).json()
    path = f"/api/v1/restaurants/{original['id']}"
    assert client.get(path).json() == original
    updated = client.patch(path, json={"name": "Ready for deletion"})
    assert updated.status_code == 200
    assert updated.json() == {**original, "name": "Ready for deletion"}
    assert updated.json() in client.get("/api/v1/restaurants").json()
    response = client.delete(path)
    assert response.status_code == 204
    assert response.content == b""
    with Session(engine) as session:
        assert session.get(Restaurant, original["id"]) is None
        assert session.get(Restaurant, other["id"]).name == "Keep me"
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404
    assert client.get("/api/v1/restaurants").json() == [other]


@pytest.mark.parametrize("has_existing", [False, True])
def test_delete_missing_restaurant_returns_404_without_changing_data(restaurant_api, has_existing):
    client, engine, _ = restaurant_api
    if has_existing:
        assert client.post("/api/v1/restaurants", json={
            "name": "Keep me", "currency": "USD", "timezone": "UTC",
        }).status_code == 201
    response = client.delete("/api/v1/restaurants/2147483647")
    assert response.status_code == 404
    assert response.json() == {"detail": "Restaurant not found."}
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Restaurant)) == int(has_existing)


@pytest.mark.parametrize("restaurant_id", ["0", "-1", "abc", "1.5", "2147483648"])
def test_delete_invalid_id_is_rejected_before_query(restaurant_api, restaurant_id):
    client, _, factory = restaurant_api

    def unexpected_query(state):
        pytest.fail("Invalid deletion ID must not query the database")

    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.delete(f"/api/v1/restaurants/{restaurant_id}")
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422


@pytest.mark.parametrize(("model", "fields"), [
    (User, {"name": "Manager", "email": "manager@example.test", "role": "manager"}),
    (MenuItem, {"name": "Historical item", "category": "main", "price": Decimal("10.00"), "is_active": False}),
    (Ingredient, {"name": "Rice", "unit": "grams", "unit_cost": Decimal("0.0030")}),
    (Order, {"status": "open"}),
    (Expense, {"category": "utilities", "amount": Decimal("12.00"), "incurred_on": date(2026, 1, 15), "description": "Synthetic expense"}),
])
def test_delete_referenced_restaurant_returns_409_and_preserves_records(restaurant_api, model, fields):
    client, engine, factory = restaurant_api
    original = client.post("/api/v1/restaurants", json={
        "name": "Referenced restaurant", "currency": "USD", "timezone": "UTC",
    }).json()
    restaurant_id = original["id"]
    with factory.begin() as session:
        session.add(model(restaurant_id=restaurant_id, **fields))
    try:
        with engine.connect() as connection:
            before = {
                table.name: list(connection.execute(select(table).order_by(table.c.id)).tuples())
                for table in Base.metadata.sorted_tables
            }
        response = client.delete(f"/api/v1/restaurants/{restaurant_id}")
        assert response.status_code == 409
        assert response.json() == {"detail": "Cannot delete a restaurant with related records."}
        assert client.get(f"/api/v1/restaurants/{restaurant_id}").json() == original
        with engine.connect() as connection:
            after = {
                table.name: list(connection.execute(select(table).order_by(table.c.id)).tuples())
                for table in Base.metadata.sorted_tables
            }
        assert after == before
    finally:
        # Remove only this test's dependent row in the guarded scratch database.
        with engine.begin() as connection:
            connection.execute(delete(model).where(model.restaurant_id == restaurant_id))


@pytest.mark.parametrize("failure_event", ["do_orm_execute", "before_commit"])
@pytest.mark.parametrize("integrity_error", [False, True])
def test_delete_database_failure_rolls_back_without_false_conflict(restaurant_api, failure_event, integrity_error, caplog):
    client, _, factory = restaurant_api
    original = client.post("/api/v1/restaurants", json={
        "name": "Preserve on failure", "currency": "USD", "timezone": "UTC",
    }).json()
    path = f"/api/v1/restaurants/{original['id']}"

    def fail(*args):
        if integrity_error:
            # A non-FK integrity error must not be labelled as related records.
            from psycopg.errors import CheckViolation

            raise IntegrityError("private-delete-sql", {}, CheckViolation("private-delete-error-marker"))
        raise SQLAlchemyError("private-delete-error-marker")

    event.listen(factory.class_, failure_event, fail)
    try:
        response = client.delete(path)
    finally:
        event.remove(factory.class_, failure_event, fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to delete restaurant."}
    assert "private-delete-error-marker" not in caplog.text
    assert "private-delete-sql" not in caplog.text
    assert client.get(path).json() == original
    assert client.delete(path).status_code == 204
