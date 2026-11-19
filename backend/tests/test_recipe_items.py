"""Recipe-item reads against an empty, migrated, disposable PostgreSQL database."""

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
from app.services import recipe_items as recipe_service
from app.models import Base, Ingredient, MenuItem, RecipeItem, Restaurant


# These tests deliberately retain the legacy development API contract.
app = create_legacy_development_app()


@pytest.fixture
def recipe_api(monkeypatch):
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
                    pytest.fail("Recipe tests require empty application tables.", pytrace=False)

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
                for model in (RecipeItem, Ingredient, MenuItem, Restaurant):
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


def path(restaurant_id=1, menu_item_id=11):
    return f"/api/v1/restaurants/{restaurant_id}/menu-items/{menu_item_id}/recipe-items"


def populate(factory):
    with factory.begin() as session:
        session.add_all([
            Restaurant(id=i, name=f"Restaurant {i}", currency="USD", timezone="UTC")
            for i in (1, 2)
        ])
        session.flush()
        session.add_all([
            MenuItem(id=11, restaurant_id=1, name="Inactive bowl", category="main", price=Decimal("12"), is_active=False),
            MenuItem(id=12, restaurant_id=1, name="Other bowl", category="main", price=Decimal("10")),
            MenuItem(id=13, restaurant_id=1, name="No recipe", category="main", price=Decimal("10")),
            MenuItem(id=21, restaurant_id=2, name="Other restaurant", category="main", price=Decimal("10")),
            Ingredient(id=101, restaurant_id=1, name="Rice", unit="grams", unit_cost=Decimal("0.0030")),
            Ingredient(id=102, restaurant_id=1, name="Inactive ingredient", unit="grams", unit_cost=Decimal("0"), is_active=False),
            Ingredient(id=201, restaurant_id=2, name="Other ingredient", unit="grams", unit_cost=Decimal("0.1")),
        ])
        session.flush()
        session.add_all([
            RecipeItem(id=40, restaurant_id=2, menu_item_id=21, ingredient_id=201, quantity_required=Decimal("2.3456")),
            RecipeItem(id=30, restaurant_id=1, menu_item_id=12, ingredient_id=101, quantity_required=Decimal("150")),
            RecipeItem(id=20, restaurant_id=1, menu_item_id=11, ingredient_id=102, quantity_required=Decimal("99999999.9999")),
            RecipeItem(id=10, restaurant_id=1, menu_item_id=11, ingredient_id=101, quantity_required=Decimal("0.0001")),
        ])


def test_scoping_inactive_records_order_precision_and_read_only(recipe_api):
    client, engine, factory = recipe_api
    populate(factory)
    before = snapshot(engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Recipe GET must not commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(factory.class_, "before_commit", unexpected_commit)
    try:
        response = client.get(path())
        other_menu = client.get(path(1, 12))
        other_restaurant = client.get(path(2, 21))
        empty = client.get(path(1, 13))
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(factory.class_, "before_commit", unexpected_commit)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 10, "restaurant_id": 1, "menu_item_id": 11, "ingredient_id": 101, "quantity_required": "0.0001"},
        {"id": 20, "restaurant_id": 1, "menu_item_id": 11, "ingredient_id": 102, "quantity_required": "99999999.9999"},
    ]
    assert other_menu.status_code == 200
    assert other_menu.json() == [
        {"id": 30, "restaurant_id": 1, "menu_item_id": 12, "ingredient_id": 101, "quantity_required": "150.0000"},
    ]
    assert other_restaurant.status_code == 200
    assert other_restaurant.json() == [
        {"id": 40, "restaurant_id": 2, "menu_item_id": 21, "ingredient_id": 201, "quantity_required": "2.3456"},
    ]
    assert empty.status_code == 200 and empty.json() == []
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    assert snapshot(engine) == before


@pytest.mark.parametrize(("restaurant_id", "menu_item_id", "detail"), [
    (2147483647, 11, "Restaurant not found."),
    (1, 2147483647, "Menu item not found."),
    (1, 21, "Menu item not found."),
    (2, 11, "Menu item not found."),
])
def test_missing_or_wrong_parent_returns_404(recipe_api, restaurant_id, menu_item_id, detail):
    client, engine, factory = recipe_api
    populate(factory)
    before = snapshot(engine)
    response = client.get(path(restaurant_id, menu_item_id))
    assert response.status_code == 404
    assert response.json() == {"detail": detail}
    assert snapshot(engine) == before


@pytest.mark.parametrize("field", ["restaurant_id", "menu_item_id"])
@pytest.mark.parametrize("value", ["0", "-1", "abc", "1.5", "2147483648", "999999999999999999999"])
def test_invalid_ids_do_not_query(recipe_api, field, value):
    client, _, factory = recipe_api

    def unexpected_query(state):
        pytest.fail("Invalid path IDs must not query")

    params = {"restaurant_id": 1, "menu_item_id": 11, field: value}
    event.listen(factory.class_, "do_orm_execute", unexpected_query)
    try:
        response = client.get(path(**params))
    finally:
        event.remove(factory.class_, "do_orm_execute", unexpected_query)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", field]


@pytest.mark.parametrize("changes", [
    {"restaurant_id": 2}, {"ingredient_id": 201},
    {"restaurant_id": 2, "ingredient_id": 201},
])
def test_inconsistent_links_reject_complete_response_without_repairs(recipe_api, changes, caplog):
    client, engine, factory = recipe_api
    populate(factory)
    with factory.begin() as session:
        # Normal foreign keys permit these cross-restaurant links. No constraint is disabled.
        session.execute(update(RecipeItem).where(RecipeItem.id == 20).values(**changes))
    before = snapshot(engine)
    response = client.get(path())
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list recipe items."}
    assert "RecipeConsistencyError" in caplog.text
    assert snapshot(engine) == before
    # The unrelated, consistent recipe remains usable.
    assert client.get(path(2, 21)).status_code == 200


def test_inconsistent_other_menu_does_not_break_requested_recipe(recipe_api):
    client, engine, factory = recipe_api
    populate(factory)
    with factory.begin() as session:
        session.execute(update(RecipeItem).where(RecipeItem.id == 30).values(ingredient_id=201))
    before = snapshot(engine)
    response = client.get(path())
    assert response.status_code == 200 and len(response.json()) == 2
    assert snapshot(engine) == before


@pytest.mark.parametrize("failed_query", [1, 2, 3])
def test_query_failures_are_sanitized_and_recover(recipe_api, failed_query, caplog):
    client, engine, factory = recipe_api
    populate(factory)
    before = snapshot(engine)
    calls = 0

    def fail(state):
        nonlocal calls
        calls += 1
        if calls == failed_query:
            raise SQLAlchemyError("private-recipe-error-marker")

    event.listen(factory.class_, "do_orm_execute", fail)
    try:
        response = client.get(path())
    finally:
        event.remove(factory.class_, "do_orm_execute", fail)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list recipe items."}
    assert "private-recipe-error-marker" not in caplog.text
    assert snapshot(engine) == before
    recovered = client.get(path())
    assert recovered.status_code == 200 and len(recovered.json()) == 2


@pytest.mark.parametrize(("row_restaurant", "ingredient_restaurant"), [(1, None), (1, 2), (2, 1)])
def test_ownership_guard_without_database(monkeypatch, row_restaurant, ingredient_restaurant):
    monkeypatch.setattr(recipe_service, "get_restaurant_by_id", lambda *args: object())
    monkeypatch.setattr(recipe_service, "get_menu_item_for_restaurant", lambda *args: object())
    good = RecipeItem(id=1, restaurant_id=1, menu_item_id=11, ingredient_id=101, quantity_required=Decimal("1"))
    bad = RecipeItem(id=2, restaurant_id=row_restaurant, menu_item_id=11, ingredient_id=102, quantity_required=Decimal("2"))
    monkeypatch.setattr(recipe_service, "get_recipe_items_with_ingredient_restaurants", lambda *args: [(good, 1), (bad, ingredient_restaurant)])
    with pytest.raises(recipe_service.RecipeConsistencyError):
        recipe_service.list_menu_item_recipe(object(), 1, 11)


def test_consistency_error_is_sanitized_without_database(monkeypatch, caplog):
    from app.api import recipe_items as recipe_api_module
    from app.main import create_legacy_development_app
    from app.core.config import CorsSettings

    def fail(*args):
        raise recipe_service.RecipeConsistencyError("private-inconsistent-link-marker")

    monkeypatch.setattr(recipe_api_module, "list_menu_item_recipe", fail)
    application = create_legacy_development_app(CorsSettings(_env_file=None, cors_allowed_origins=[]))
    application.dependency_overrides[get_db] = lambda: object()
    with TestClient(application) as client:
        response = client.get(path())
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to list recipe items."}
    assert "private-inconsistent-link-marker" not in caplog.text


def test_openapi_exposes_recipe_read_contract_without_database():
    schema = app.openapi()
    route = schema["paths"]["/api/v1/restaurants/{restaurant_id}/menu-items/{menu_item_id}/recipe-items"]
    assert set(route) == {"get"}
    operation = route["get"]
    assert {"200", "404", "422", "500"} <= set(operation["responses"])
    assert {p["name"] for p in operation["parameters"]} == {"restaurant_id", "menu_item_id"}
    for parameter in operation["parameters"]:
        assert parameter["in"] == "path"
        assert parameter["schema"]["exclusiveMinimum"] == 0
        assert parameter["schema"]["maximum"] == 2147483647
    response = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response["type"] == "array"
    item = schema["components"]["schemas"][response["items"]["$ref"].rsplit("/", 1)[1]]
    assert set(item["required"]) == {"id", "restaurant_id", "menu_item_id", "ingredient_id", "quantity_required"}
    assert item["properties"]["quantity_required"]["type"] == "string"
