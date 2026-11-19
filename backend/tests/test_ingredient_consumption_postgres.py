"""Opt-in ingredient-consumption HTTP checks against an empty, migrated scratch PostgreSQL DB."""

import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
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


DATES = {"start_date": "2026-01-15", "end_date": "2026-01-15"}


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
def consumption_db(monkeypatch):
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
                    pytest.fail("Consumption tests require empty application tables.", pytrace=False)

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
            application = create_legacy_development_app(CorsSettings(_env_file=None))
            with TestClient(application) as client:
                yield SimpleNamespace(
                    client=client, engine=engine, factory=factory,
                    restaurant_id=restaurant_id,
                )
        finally:
            # The database was verified empty before our fixture populated it.
            with engine.begin() as connection:
                for table in reversed(Base.metadata.sorted_tables):
                    connection.execute(delete(table))
    finally:
        engine.dispose()


def read_consumption(db, *, restaurant_id=None, params=None):
    """Every GET must leave records/sequences unchanged and release its session."""
    before = snapshot(db.engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Consumption GET must not commit.")

    event.listen(db.engine, "before_cursor_execute", capture)
    event.listen(db.factory.class_, "before_commit", unexpected_commit)
    try:
        identifier = db.restaurant_id if restaurant_id is None else restaurant_id
        response = db.client.get(
            f"/api/v1/restaurants/{identifier}/inventory/consumption",
            params=DATES if params is None else params,
        )
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
        event.remove(db.factory.class_, "before_commit", unexpected_commit)
    assert db.engine.pool.checkedout() == 0
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in statements)
    assert snapshot(db.engine) == before
    return response, statements


def test_seed_usage_matches_independent_expectations(consumption_db):
    response, statements = read_consumption(consumption_db)
    assert response.status_code == 200
    body = response.json()
    assert body["restaurant_id"] == consumption_db.restaurant_id
    assert body["timezone"] == "America/Los_Angeles"
    assert body["start_date"] == body["end_date"] == "2026-01-15"
    assert body["calculation_basis"] == "current_recipes"
    assert [(r["name"], r["unit"], r["estimated_quantity"]) for r in body["ingredients"]] == [
        ("Rice", "grams", "400.0000"),
        ("Chickpeas", "grams", "200.0000"),
        ("Tomato", "grams", "100.0000"),
    ]
    assert len(statements) == 3


def add_sale(session, restaurant_id, menu_id, completion, quantity=1, status="completed"):
    order = Order(
        restaurant_id=restaurant_id, status=status,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        completed_at=completion, recorded_by_user_id=None,
    )
    session.add(order)
    session.flush()
    session.add(OrderItem(
        restaurant_id=restaurant_id, order_id=order.id, menu_item_id=menu_id,
        quantity=quantity, sale_price=Decimal("0"),
    ))
    session.flush()


def test_scopes_restaurants_and_distinguishes_empty_from_missing(consumption_db):
    db = consumption_db
    with db.factory.begin() as session:
        other = Restaurant(name="Other synthetic", currency="USD", timezone="UTC")
        empty = Restaurant(name="Empty synthetic", currency="USD", timezone="UTC")
        session.add_all([other, empty])
        session.flush()
        menu = MenuItem(restaurant_id=other.id, name="Other menu", category="test", price=Decimal("1"))
        ingredient = Ingredient(
            restaurant_id=other.id, name="Other ingredient", unit="pieces", unit_cost=Decimal("1")
        )
        session.add_all([menu, ingredient])
        session.flush()
        session.add(RecipeItem(
            restaurant_id=other.id, menu_item_id=menu.id,
            ingredient_id=ingredient.id, quantity_required=Decimal("2"),
        ))
        add_sale(session, other.id, menu.id, datetime(2026, 1, 15, 18, tzinfo=timezone.utc), quantity=3)
        other_id, empty_id = other.id, empty.id
    own, _ = read_consumption(db)
    assert own.status_code == 200
    assert [r["estimated_quantity"] for r in own.json()["ingredients"]] == ["400.0000", "200.0000", "100.0000"]
    other, _ = read_consumption(db, restaurant_id=other_id)
    assert other.status_code == 200
    assert other.json()["timezone"] == "UTC"
    assert [(r["name"], r["estimated_quantity"]) for r in other.json()["ingredients"]] == [("Other ingredient", "6.0000")]
    empty, statements = read_consumption(db, restaurant_id=empty_id)
    assert empty.status_code == 200 and empty.json()["ingredients"] == []
    assert len(statements) == 2
    missing, statements = read_consumption(db, restaurant_id=2147483647)
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Restaurant not found."}
    assert len(statements) == 1


def test_repeated_menu_lines_count_once_per_line_and_ignore_price_and_active_flags(consumption_db):
    db = consumption_db
    with db.factory.begin() as session:
        bowl = session.scalar(select(MenuItem).where(MenuItem.name == "Rice and Chickpea Bowl"))
        completed = session.scalar(select(Order).where(Order.status == "completed"))
        session.add(OrderItem(
            restaurant_id=db.restaurant_id, order_id=completed.id, menu_item_id=bowl.id,
            quantity=3, sale_price=Decimal("0"),
        ))
        stamp = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)
        add_sale(session, db.restaurant_id, bowl.id, stamp, quantity=2)
        add_sale(session, db.restaurant_id, bowl.id, stamp, quantity=99, status="cancelled")
        add_sale(session, db.restaurant_id, bowl.id, None, quantity=99, status="open")
        for menu in session.scalars(select(MenuItem)):
            menu.is_active = False
            menu.price = Decimal("99")
        for ingredient in session.scalars(select(Ingredient)):
            ingredient.is_active = False
            ingredient.unit_cost = Decimal("100")
    response, statements = read_consumption(db)
    assert response.status_code == 200
    # Seven bowls plus one rice side; a recipe is not multiplied by join fan-out.
    assert [r["estimated_quantity"] for r in response.json()["ingredients"]] == [
        "1150.0000", "700.0000", "350.0000",
    ]
    assert len(statements) == 3


def test_estimate_is_independent_of_inventory_and_tracks_current_recipe(consumption_db):
    db = consumption_db
    with db.factory.begin() as session:
        session.execute(delete(Inventory))
        recipe = session.scalar(
            select(RecipeItem)
            .join(MenuItem, MenuItem.id == RecipeItem.menu_item_id)
            .join(Ingredient, Ingredient.id == RecipeItem.ingredient_id)
            .where(MenuItem.name == "Rice and Chickpea Bowl", Ingredient.name == "Rice")
        )
        recipe.quantity_required = Decimal("175")
    response, _ = read_consumption(db)
    assert response.status_code == 200
    assert response.json()["calculation_basis"] == "current_recipes"
    assert [r["estimated_quantity"] for r in response.json()["ingredients"]] == [
        "450.0000", "200.0000", "100.0000",
    ]


@pytest.mark.parametrize(("day", "start", "end"), [
    ("2026-01-15", "2026-01-15T08:00:00+00:00", "2026-01-16T08:00:00+00:00"),
    ("2026-03-08", "2026-03-08T08:00:00+00:00", "2026-03-09T07:00:00+00:00"),
    ("2026-11-01", "2026-11-01T07:00:00+00:00", "2026-11-02T08:00:00+00:00"),
])
def test_completion_midnight_and_dst_boundaries(consumption_db, day, start, end):
    db = consumption_db
    lower, upper = datetime.fromisoformat(start), datetime.fromisoformat(end)
    with db.factory.begin() as session:
        for order in session.scalars(select(Order)):
            order.status = "cancelled"
        menu_id = session.scalar(select(MenuItem.id).where(MenuItem.name == "Rice and Chickpea Bowl"))
        for stamp in [lower - timedelta(microseconds=1), lower, upper - timedelta(microseconds=1), upper]:
            add_sale(session, db.restaurant_id, menu_id, stamp)
    response, _ = read_consumption(db, params={"start_date": day, "end_date": day})
    assert response.status_code == 200
    assert [r["estimated_quantity"] for r in response.json()["ingredients"]] == [
        "300.0000", "200.0000", "100.0000",
    ]


def test_no_sales_period_does_not_require_unrelated_recipes(consumption_db):
    db = consumption_db
    with db.factory.begin() as session:
        session.execute(delete(RecipeItem))
    response, _ = read_consumption(db, params={"start_date": "2026-01-16", "end_date": "2026-01-16"})
    assert response.status_code == 200
    assert response.json()["ingredients"] == []


@pytest.mark.parametrize("problem", [
    "null_completion", "empty_order", "missing_recipe", "wrong_item",
    "wrong_menu", "wrong_recipe", "wrong_ingredient", "blank_unit", "timezone",
])
def test_database_permitted_inconsistencies_fail_without_partial_totals(consumption_db, problem, caplog):
    db = consumption_db
    with db.factory.begin() as session:
        order = session.scalar(select(Order).where(Order.status == "completed"))
        item = session.scalar(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id))
        recipe = session.scalar(select(RecipeItem).where(RecipeItem.menu_item_id == item.menu_item_id))
        if problem == "null_completion":
            order.completed_at = None
        elif problem == "empty_order":
            session.execute(delete(OrderItem).where(OrderItem.order_id == order.id))
        elif problem == "missing_recipe":
            session.execute(delete(RecipeItem).where(RecipeItem.menu_item_id == item.menu_item_id))
        elif problem == "blank_unit":
            session.get(Ingredient, recipe.ingredient_id).unit = " "
        elif problem == "timezone":
            session.get(Restaurant, db.restaurant_id).timezone = "private-zone-marker"
        else:
            other = Restaurant(name="Other synthetic", currency="USD", timezone="UTC")
            session.add(other)
            session.flush()
            if problem == "wrong_item":
                item.restaurant_id = other.id
            elif problem == "wrong_menu":
                session.get(MenuItem, item.menu_item_id).restaurant_id = other.id
            elif problem == "wrong_recipe":
                recipe.restaurant_id = other.id
            elif problem == "wrong_ingredient":
                session.get(Ingredient, recipe.ingredient_id).restaurant_id = other.id
    response, _ = read_consumption(db)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load ingredient consumption."}
    assert "IngredientConsumptionConsistencyError" in caplog.text
    assert "private-zone-marker" not in caplog.text + response.text
    if problem == "null_completion":
        outside, _ = read_consumption(db, params={"start_date": "2025-01-01", "end_date": "2025-01-01"})
        assert outside.status_code == 500


def test_large_numeric_aggregate_round_trips_exactly(consumption_db):
    db = consumption_db
    with db.factory.begin() as session:
        order = session.scalar(select(Order).where(Order.status == "completed"))
        for item in session.scalars(select(OrderItem).where(OrderItem.order_id == order.id)):
            item.quantity = 2147483647
        for recipe in session.scalars(select(RecipeItem)):
            recipe.quantity_required = Decimal("99999999.9999")
    response, _ = read_consumption(db)
    assert response.status_code == 200
    quantities = {r["name"]: r["estimated_quantity"] for r in response.json()["ingredients"]}
    assert quantities == {
        "Rice": "429496729399570503.2706",
        "Chickpeas": "214748364699785251.6353",
        "Tomato": "214748364699785251.6353",
    }


@pytest.mark.parametrize("params", [
    {}, {**DATES, "start_date": "20260115"}, {**DATES, "timezone": "UTC"},
    [*DATES.items(), ("start_date", "2026-01-15")],
])
def test_bad_requests_do_not_execute_sql(consumption_db, params):
    response, statements = read_consumption(consumption_db, params=params)
    assert response.status_code == 422
    assert not statements


def test_real_recipe_query_error_is_sanitized_and_next_request_recovers(consumption_db, caplog):
    db = consumption_db

    def fail_query(connection, cursor, statement, parameters, context, executemany):
        if "FROM recipe_items LEFT OUTER JOIN ingredients" in statement:
            return "SELECT 1 / 0", {}
        return statement, parameters

    event.listen(db.engine, "before_cursor_execute", fail_query, retval=True)
    try:
        response, _ = read_consumption(db)
    finally:
        event.remove(db.engine, "before_cursor_execute", fail_query)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load ingredient consumption."}
    assert "DataError" in caplog.text
    assert "division by zero" not in response.text + caplog.text
    assert "SELECT 1 / 0" not in response.text + caplog.text
    recovered, _ = read_consumption(db)
    assert recovered.status_code == 200
    assert recovered.json()["ingredients"][0]["estimated_quantity"] == "400.0000"
