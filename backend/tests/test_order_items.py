"""Order-item reads against an empty, migrated, disposable PostgreSQL database."""

import os
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import create_legacy_development_app
from app.api.dependencies import get_db
from app.services import order_items as order_item_service
from app.models import Base, MenuItem, Order, OrderItem, Restaurant


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


@pytest.fixture
def order_items_api(monkeypatch):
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
                    pytest.fail("Order item tests require empty application tables.", pytrace=False)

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


def path(restaurant_id=1, order_id=11):
    return f"/api/v1/restaurants/{restaurant_id}/orders/{order_id}/items"


def populate(factory):
    with factory.begin() as session:
        session.add_all([
            Restaurant(id=i, name=f"Restaurant {i}", currency="USD", timezone="UTC")
            for i in (1, 2)
        ])
        session.flush()
        session.add_all([
            Order(id=11, restaurant_id=1, status="completed"),
            Order(id=12, restaurant_id=1, status="cancelled"),
            # Legacy empty order: the current schema permits it; reads do not repair it.
            Order(id=13, restaurant_id=1, status="open"),
            Order(id=21, restaurant_id=2, status="open"),
            MenuItem(id=101, restaurant_id=1, name="Bowl", category="Main", price=Decimal("12.00")),
            MenuItem(id=102, restaurant_id=1, name="Inactive bowl", category="Main", price=Decimal("15.00"), is_active=False),
            MenuItem(id=201, restaurant_id=2, name="Other bowl", category="Main", price=Decimal("10.00")),
        ])
        session.flush()
        session.add_all([
            OrderItem(id=40, restaurant_id=2, order_id=21, menu_item_id=201, quantity=2, sale_price=Decimal("9.50")),
            OrderItem(id=30, restaurant_id=1, order_id=12, menu_item_id=101, quantity=3, sale_price=Decimal("11.50")),
            OrderItem(id=20, restaurant_id=1, order_id=11, menu_item_id=102, quantity=2147483647, sale_price=Decimal("99999999.99")),
            # Repeated menu items remain separate lines; zero captured price is valid.
            OrderItem(id=10, restaurant_id=1, order_id=11, menu_item_id=102, quantity=1, sale_price=Decimal("0.00")),
        ])


def test_scoping_statuses_inactive_menu_prices_and_read_only(order_items_api):
    client, engine, factory = order_items_api
    populate(factory)
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Order item GET must not commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(factory.class_, "before_commit", unexpected_commit)
    try:
        response = client.get(path())
        other_order = client.get(path(1, 12))
        other_restaurant = client.get(path(2, 21))
        empty = client.get(path(1, 13))
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(factory.class_, "before_commit", unexpected_commit)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "restaurant_id": 1, "order_id": 11, "menu_item_id": 102, "quantity": 1, "sale_price": "0.00"},
        {"id": 20, "restaurant_id": 1, "order_id": 11, "menu_item_id": 102, "quantity": 2147483647, "sale_price": "99999999.99"},
    ]
    assert other_order.status_code == 200
    assert other_order.json() == [
        {"id": 30, "restaurant_id": 1, "order_id": 12, "menu_item_id": 101, "quantity": 3, "sale_price": "11.50"},
    ]
    assert other_restaurant.status_code == 200
    assert other_restaurant.json() == [
        {"id": 40, "restaurant_id": 2, "order_id": 21, "menu_item_id": 201, "quantity": 2, "sale_price": "9.50"},
    ]
    assert empty.status_code == 200 and empty.json() == []
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    assert snapshot(engine) == before


@pytest.mark.parametrize(("restaurant_id", "order_id", "detail"), [
    (2147483647, 11, "Restaurant not found."),
    (1, 2147483647, "Order not found."),
    (1, 21, "Order not found."),
    (2, 11, "Order not found."),
])
def test_missing_or_wrong_parent_returns_404(order_items_api, restaurant_id, order_id, detail):
    client, engine, factory = order_items_api
    populate(factory)
    before = snapshot(engine)
    response = client.get(path(restaurant_id, order_id))
    assert response.status_code == 404
    assert response.json() == {"detail": detail}
    assert snapshot(engine) == before


@pytest.mark.parametrize("field", ["restaurant_id", "order_id"])
@pytest.mark.parametrize("value", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_invalid_ids_do_not_query(order_items_api, field, value):
    client, _, factory = order_items_api

    def unexpected_query(state):
        pytest.fail("Invalid path IDs must not query")

    params = {"restaurant_id": 1, "order_id": 11, field: value}
    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(path(**params))
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", field]


@pytest.mark.parametrize("changes", [
    {"restaurant_id": 2}, {"menu_item_id": 201},
    {"restaurant_id": 2, "menu_item_id": 201},
])
def test_inconsistent_links_reject_complete_response_without_repairs(order_items_api, changes, caplog):
    client, engine, factory = order_items_api
    populate(factory)
    with factory.begin() as session:
        # Normal foreign keys permit these cross-restaurant links. No constraint is disabled.
        session.execute(update(OrderItem).where(OrderItem.id == 20).values(**changes))
    before = snapshot(engine)
    response = client.get(path())
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list order items."}
    assert "OrderItemConsistencyError" in caplog.text
    assert snapshot(engine) == before
    # The unrelated, consistent order remains readable.
    assert client.get(path(2, 21)).status_code == 200


def test_inconsistent_other_order_does_not_break_requested_items(order_items_api):
    client, engine, factory = order_items_api
    populate(factory)
    with factory.begin() as session:
        session.execute(update(OrderItem).where(OrderItem.id == 30).values(menu_item_id=201))
    before = snapshot(engine)
    response = client.get(path())
    assert response.status_code == 200 and len(response.json()) == 2
    assert snapshot(engine) == before


@pytest.mark.parametrize("failed_query", [1, 2, 3])
def test_query_failures_are_sanitized_and_recover(order_items_api, failed_query, caplog):
    client, engine, factory = order_items_api
    populate(factory)
    before = snapshot(engine)
    calls = 0

    def fail(state):
        nonlocal calls
        calls += 1
        if calls == failed_query:
            raise SQLAlchemyError("private-order_items-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get(path())
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list order items."}
    assert "private-order_items-error-marker" not in caplog.text
    assert snapshot(engine) == before
    recovered = client.get(path())
    assert recovered.status_code == 200 and len(recovered.json()) == 2


@pytest.mark.parametrize(("row_restaurant", "menu_restaurant"), [(1, None), (1, 2), (2, 1)])
def test_ownership_guard_without_database(monkeypatch, row_restaurant, menu_restaurant):
    monkeypatch.setattr(order_item_service, "get_restaurant_by_id", lambda *args: object())
    monkeypatch.setattr(order_item_service, "get_order_for_restaurant", lambda *args: object())
    good = OrderItem(id=1, restaurant_id=1, order_id=11, menu_item_id=101, quantity=1, sale_price=Decimal("1"))
    bad = OrderItem(id=2, restaurant_id=row_restaurant, order_id=11, menu_item_id=102, quantity=2, sale_price=Decimal("2"))
    monkeypatch.setattr(order_item_service, "get_order_items_with_menu_restaurants", lambda *args: [(good, 1), (bad, menu_restaurant)])
    with pytest.raises(order_item_service.OrderItemConsistencyError):
        order_item_service.list_order_items(object(), 1, 11)


def test_consistency_error_is_sanitized_without_database(monkeypatch, caplog):
    from app.api import order_items as order_items_api_module
    from app.main import create_legacy_development_app
    from app.core.config import CorsSettings

    def fail(*args):
        raise order_item_service.OrderItemConsistencyError("private-inconsistent-link-marker")

    monkeypatch.setattr(order_items_api_module, "list_order_items", fail)
    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[]))
    application.dependency_overrides[get_db] = lambda: object()
    with TestClient(application) as client:
        response = client.get(path())
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list order items."}
    assert "private-inconsistent-link-marker" not in caplog.text


def test_openapi_exposes_order_items_read_contract_without_database():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants/{restaurant_id}/orders/{order_id}/items"]
    assert set(route) == {"get"}
    operation = route["get"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    assert {p["name"] for p in operation["parameters"]} == {"restaurant_id", "order_id"}
    for parameter in operation["parameters"]:
        assert parameter["in"] == "path"
        assert parameter["schema"]["exclusiveMinimum"] == 0
        assert parameter["schema"]["maximum"] == 2147483647
    response = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response["type"] == "array"
    item = schema["components"]["schemas"][response["items"]["$ref"].rsplit("/", 1)[1]]
    assert set(item["required"]) == {"id", "restaurant_id", "order_id", "menu_item_id", "quantity", "sale_price"}
    assert item["properties"]["sale_price"]["type"] == "string"


@pytest.mark.parametrize(("missing", "detail"), [
    ("restaurant", "Restaurant not found."), ("order", "Order not found."),
])
def test_parent_failures_stop_before_item_query_without_database(monkeypatch, missing, detail):
    from app.main import create_legacy_development_app
    from app.core.config import CorsSettings

    def unexpected_query(*args):
        pytest.fail("Missing parent must not query descendants")

    monkeypatch.setattr(order_item_service, "get_restaurant_by_id", lambda *args: None if missing == "restaurant" else object())
    monkeypatch.setattr(order_item_service, "get_order_for_restaurant", unexpected_query if missing == "restaurant" else lambda *args: None)
    monkeypatch.setattr(order_item_service, "get_order_items_with_menu_restaurants", unexpected_query)
    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[]))
    application.dependency_overrides[get_db] = lambda: object()
    with TestClient(application) as client:
        response = client.get(path())
    assert response.status_code == 404
    assert response.json() == {"detail": detail}


@pytest.mark.parametrize("empty", [False, True])
def test_http_service_serialization_without_database(monkeypatch, empty):
    from app.main import create_legacy_development_app
    from app.core.config import CorsSettings

    row = OrderItem(id=1, restaurant_id=1, order_id=11, menu_item_id=101, quantity=2, sale_price=Decimal("11.50"))
    before = (row.quantity, row.sale_price)
    calls = []

    def get_parent(session, restaurant_id, order_id):
        calls.append((restaurant_id, order_id))
        return object()

    monkeypatch.setattr(order_item_service, "get_restaurant_by_id", lambda *args: object())
    monkeypatch.setattr(order_item_service, "get_order_for_restaurant", get_parent)
    monkeypatch.setattr(order_item_service, "get_order_items_with_menu_restaurants", lambda *args: [] if empty else [(row, 1)])
    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[]))
    application.dependency_overrides[get_db] = lambda: object()
    with TestClient(application) as client:
        response = client.get(path())
    assert response.status_code == 200
    assert response.json() == ([] if empty else [{
        "id": 1, "restaurant_id": 1, "order_id": 11, "menu_item_id": 101,
        "quantity": 2, "sale_price": "11.50",
    }])
    assert calls == [(1, 11)]
    assert (row.quantity, row.sale_price) == before
