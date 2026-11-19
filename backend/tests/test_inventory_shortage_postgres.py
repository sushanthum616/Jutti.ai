"""Opt-in inventory-shortage HTTP checks against an empty, migrated scratch PostgreSQL DB."""

import os
from pathlib import Path
from decimal import Decimal
from types import SimpleNamespace

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import CorsSettings
from app.main import create_legacy_development_app
from app.models import Base, Ingredient, Inventory, MenuItem, Order, OrderItem, RecipeItem, Restaurant
from app.seed import seed_demo


def snapshot(engine):
    """Compare application records and sequence state without printing data."""
    with engine.connect() as connection:
        rows = {
            table.name: list(connection.execute(select(table).order_by(table.c.id)).tuples())
            for table in Base.metadata.sorted_tables
        }
        sequences = {}
        quote = engine.dialect.identifier_preparer.quote
        for name in inspect(connection).get_sequence_names(schema="public"):
            sequences[name] = tuple(connection.execute(text(
                f"SELECT last_value, is_called FROM public.{quote(name)}"
            )).one())
        return rows, sequences


@pytest.fixture
def shortage_db(monkeypatch):
    raw_url = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("Requires an empty, migrated local PostgreSQL test database.")
    url = make_url(raw_url)
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")
    ):
        pytest.fail("Refusing to test outside a local restropilot_seed_test_* database.", pytrace=False)

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    expected_revision = ScriptDirectory.from_config(config).get_current_head()
    assert expected_revision is not None

    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == url.database
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == expected_revision
            assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            for table in Base.metadata.sorted_tables:
                if connection.scalar(select(func.count()).select_from(table)):
                    pytest.fail("Shortage tests require empty application tables.", pytrace=False)

        # Keep get_db itself intact: requests use its real session lifecycle.
        from app.core import database

        class TestSession(Session):
            pass

        factory = sessionmaker(bind=engine, class_=TestSession, autoflush=False)
        monkeypatch.setattr(database, "SessionLocal", factory)
        try:
            with factory.begin() as session:
                assert seed_demo(session)
                restaurant_id = session.scalar(select(Restaurant.id))
                menu_ids = dict(session.execute(select(MenuItem.name, MenuItem.id)).all())
            application = create_legacy_development_app(CorsSettings(_env_file=None))
            with TestClient(application) as client:
                yield SimpleNamespace(
                    client=client, engine=engine, factory=factory,
                    restaurant_id=restaurant_id, menu_ids=menu_ids,
                )
        finally:
            # The database was verified empty before our fixture populated it.
            with engine.begin() as connection:
                for table in reversed(Base.metadata.sorted_tables):
                    connection.execute(delete(table))
    finally:
        engine.dispose()


def preview(db, *, restaurant_id=None, plan=None, params=None):
    """Every preview must execute SELECTs only and leave data/sequences unchanged."""
    before = snapshot(db.engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Shortage preview must not commit.")

    event.listen(db.engine, "before_cursor_execute", capture)
    event.listen(db.factory.class_, "before_commit", unexpected_commit)
    try:
        identifier = db.restaurant_id if restaurant_id is None else restaurant_id
        payload = {"items": [
            {"menu_item_id": db.menu_ids["Rice and Chickpea Bowl"], "quantity": 40},
            {"menu_item_id": db.menu_ids["Rice Side"], "quantity": 10},
        ]} if plan is None else plan
        response = db.client.post(
            f"/api/v1/restaurants/{identifier}/inventory/shortages/preview",
            json=payload, params=params,
        )
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
        event.remove(db.factory.class_, "before_commit", unexpected_commit)
    assert db.engine.pool.checkedout() == 0
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in statements)
    assert snapshot(db.engine) == before
    return response, statements


def test_seed_plan_exact_totals_shared_ingredient_and_repeatability(shortage_db):
    db = shortage_db
    first, statements = preview(db)
    assert first.status_code == 200
    body = first.json()
    assert body["restaurant_id"] == db.restaurant_id
    assert body["calculation_basis"] == "current_recipes_and_saved_stock"
    assert body["items"] == [
        {"menu_item_id": db.menu_ids["Rice and Chickpea Bowl"], "quantity": 40},
        {"menu_item_id": db.menu_ids["Rice Side"], "quantity": 10},
    ]
    assert [(r["name"], r["unit"], r["required_quantity"], r["quantity_on_hand"],
             r["shortage_quantity"], r["status"]) for r in body["ingredients"]] == [
        ("Rice", "grams", "7000.0000", "5000.0000", "2000.0000", "shortage"),
        ("Chickpeas", "grams", "4000.0000", "3000.0000", "1000.0000", "shortage"),
        ("Tomato", "grams", "2000.0000", "2000.0000", "0.0000", "sufficient"),
    ]
    assert all(r["stock_updated_at"] == "2026-01-15T18:00:00Z" for r in body["ingredients"])
    assert len(statements) == 4
    second, _ = preview(db)
    assert second.json() == body


def test_missing_zero_and_surplus_stock_are_distinct(shortage_db):
    db = shortage_db
    with db.factory.begin() as session:
        rows = dict(session.execute(select(Ingredient.name, Inventory).join(
            Inventory, Inventory.ingredient_id == Ingredient.id
        )).all())
        rows["Rice"].quantity_on_hand = Decimal("0")
        rows["Tomato"].quantity_on_hand = Decimal("2500")
        session.delete(rows["Chickpeas"])
    response, _ = preview(db)
    assert response.status_code == 200
    rows = {r["name"]: r for r in response.json()["ingredients"]}
    assert rows["Rice"]["status"] == "shortage"
    assert rows["Rice"]["shortage_quantity"] == "7000.0000"
    assert rows["Chickpeas"]["status"] == "unknown_stock"
    assert rows["Chickpeas"]["required_quantity"] == "4000.0000"
    assert all(rows["Chickpeas"][key] is None for key in [
        "quantity_on_hand", "shortage_quantity", "stock_updated_at",
    ])
    assert rows["Tomato"]["status"] == "sufficient"
    assert rows["Tomato"]["shortage_quantity"] == "0.0000"


def test_restaurant_scope_missing_menu_and_missing_restaurant(shortage_db):
    db = shortage_db
    with db.factory.begin() as session:
        other = Restaurant(name="Other synthetic", currency="USD", timezone="UTC")
        session.add(other)
        session.flush()
        menu = MenuItem(restaurant_id=other.id, name="Other menu", category="test", price=Decimal("1"))
        ingredient = Ingredient(restaurant_id=other.id, name="Other ingredient", unit="pieces", unit_cost=Decimal("1"))
        session.add_all([menu, ingredient])
        session.flush()
        session.add(RecipeItem(restaurant_id=other.id, menu_item_id=menu.id,
                               ingredient_id=ingredient.id, quantity_required=Decimal("2")))
        session.add(Inventory(restaurant_id=other.id, ingredient_id=ingredient.id, quantity_on_hand=Decimal("1")))
        other_id, other_menu = other.id, menu.id
    own, _ = preview(db)
    assert own.status_code == 200 and len(own.json()["ingredients"]) == 3
    plan = {"items": [{"menu_item_id": other_menu, "quantity": 3}]}
    other, _ = preview(db, restaurant_id=other_id, plan=plan)
    assert other.status_code == 200
    assert [(r["name"], r["required_quantity"], r["shortage_quantity"]) for r in other.json()["ingredients"]] == [
        ("Other ingredient", "6.0000", "5.0000"),
    ]
    foreign, _ = preview(db, plan=plan)
    assert foreign.status_code == 404
    assert foreign.json() == {"detail": "One or more planned menu items were not found in this restaurant."}
    partial, _ = preview(db, plan={"items": [
        {"menu_item_id": db.menu_ids["Rice Side"], "quantity": 1},
        {"menu_item_id": other_menu, "quantity": 3},
    ]})
    assert partial.status_code == 404
    missing_menu, _ = preview(db, plan={"items": [{"menu_item_id": 2147483647, "quantity": 1}]})
    assert missing_menu.status_code == 404
    missing, statements = preview(db, restaurant_id=2147483647)
    assert missing.status_code == 404 and missing.json() == {"detail": "Restaurant not found."}
    assert len(statements) == 1


def test_uses_current_recipe_not_sales_or_active_flags(shortage_db):
    db = shortage_db
    with db.factory.begin() as session:
        for menu in session.scalars(select(MenuItem)):
            menu.is_active = False
        for ingredient in session.scalars(select(Ingredient)):
            ingredient.is_active = False
        # Remove historical sales in the scratch DB: plans do not depend on orders.
        session.execute(delete(OrderItem))
        session.execute(delete(Order))
        recipe = session.scalar(select(RecipeItem).join(
            Ingredient, Ingredient.id == RecipeItem.ingredient_id
        ).where(RecipeItem.menu_item_id == db.menu_ids["Rice and Chickpea Bowl"], Ingredient.name == "Rice"))
        recipe.quantity_required = Decimal("175")
    response, _ = preview(db)
    assert response.status_code == 200
    rice = response.json()["ingredients"][0]
    assert rice["required_quantity"] == "8000.0000"
    assert rice["shortage_quantity"] == "3000.0000"


@pytest.mark.parametrize("problem", ["missing_recipe", "wrong_recipe", "wrong_ingredient", "wrong_stock", "extra_wrong_stock", "blank_unit"])
def test_database_permitted_inconsistencies_fail_without_partial_results(shortage_db, problem, caplog):
    db = shortage_db
    with db.factory.begin() as session:
        recipe = session.scalar(select(RecipeItem).order_by(RecipeItem.id))
        ingredient = session.get(Ingredient, recipe.ingredient_id)
        if problem == "missing_recipe":
            session.execute(delete(RecipeItem).where(RecipeItem.menu_item_id == db.menu_ids["Rice Side"]))
        elif problem == "blank_unit":
            ingredient.unit = " "
        else:
            other = Restaurant(name="Other synthetic", currency="USD", timezone="UTC")
            session.add(other)
            session.flush()
            if problem == "wrong_recipe":
                recipe.restaurant_id = other.id
            elif problem == "wrong_ingredient":
                ingredient.restaurant_id = other.id
            elif problem == "wrong_stock":
                session.scalar(select(Inventory).where(Inventory.ingredient_id == ingredient.id)).restaurant_id = other.id
            else:
                session.add(Inventory(restaurant_id=other.id, ingredient_id=ingredient.id, quantity_on_hand=Decimal("999")))
    response, _ = preview(db)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to calculate inventory shortages."}
    assert "InventoryShortageConsistencyError" in caplog.text


def test_maximum_numeric_quantities_round_trip_exactly(shortage_db):
    db = shortage_db
    with db.factory.begin() as session:
        for recipe in session.scalars(select(RecipeItem)):
            recipe.quantity_required = Decimal("99999999.9999")
    response, _ = preview(db, plan={"items": [
        {"menu_item_id": menu_id, "quantity": 2147483647} for menu_id in db.menu_ids.values()
    ]})
    assert response.status_code == 200
    rice = response.json()["ingredients"][0]
    assert rice["required_quantity"] == "429496729399570503.2706"
    assert rice["shortage_quantity"] == "429496729399565503.2706"


@pytest.mark.parametrize("plan,params,identifier", [
    ({}, None, None),
    ({"items": []}, None, None),
    ({"items": [{"menu_item_id": 1, "quantity": True}]}, None, None),
    ({"items": [{"menu_item_id": 1, "quantity": 1}] * 2}, None, None),
    (None, {"start_date": "2026-01-15"}, None),
    (None, None, 0),
])
def test_invalid_requests_execute_no_sql(shortage_db, plan, params, identifier):
    response, statements = preview(shortage_db, plan=plan, params=params, restaurant_id=identifier)
    assert response.status_code == 422 and not statements


@pytest.mark.parametrize("query_fragment", [
    "FROM menu_items WHERE menu_items.id IN",
    "FROM recipe_items LEFT OUTER JOIN",
    "FROM inventory WHERE inventory.ingredient_id IN",
])
def test_real_query_errors_are_sanitized_and_next_request_recovers(shortage_db, caplog, query_fragment):
    db = shortage_db

    def fail_query(connection, cursor, statement, parameters, context, executemany):
        # Match the API read, not the safety snapshot before/after the request.
        if query_fragment in " ".join(statement.split()):
            return "SELECT 1 / 0", {}
        return statement, parameters

    event.listen(db.engine, "before_cursor_execute", fail_query, retval=True)
    try:
        response, _ = preview(db)
    finally:
        event.remove(db.engine, "before_cursor_execute", fail_query)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to calculate inventory shortages."}
    assert "DataError" in caplog.text
    assert "division by zero" not in caplog.text + response.text
    assert "SELECT 1 / 0" not in caplog.text + response.text
    recovered, _ = preview(db)
    assert recovered.status_code == 200
    assert recovered.json()["ingredients"][0]["shortage_quantity"] == "2000.0000"
