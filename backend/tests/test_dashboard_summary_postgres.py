"""Opt-in dashboard HTTP checks against an empty, migrated scratch PostgreSQL DB."""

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
from app.models import Base, MenuItem, Order, OrderItem, Restaurant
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
def dashboard_db(monkeypatch):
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
                    pytest.fail("Dashboard tests require empty application tables.", pytrace=False)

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


def read_summary(db, *, restaurant_id=None, params=None):
    """Every GET must leave records/sequences unchanged and release its session."""
    before = snapshot(db.engine)
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def unexpected_commit(session):
        pytest.fail("Dashboard GET must not commit.")

    event.listen(db.engine, "before_cursor_execute", capture)
    event.listen(db.factory.class_, "before_commit", unexpected_commit)
    try:
        identifier = db.restaurant_id if restaurant_id is None else restaurant_id
        response = db.client.get(
            f"/api/v1/restaurants/{identifier}/dashboard/summary",
            params=DATES if params is None else params,
        )
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
        event.remove(db.factory.class_, "before_commit", unexpected_commit)
    assert db.engine.pool.checkedout() == 0
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in statements)
    assert snapshot(db.engine) == before
    return response, statements


def add_sale(session, restaurant_id, menu_id, completion, price, quantity=1, status="completed"):
    order = Order(
        restaurant_id=restaurant_id, status=status,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        completed_at=completion, recorded_by_user_id=None,
    )
    session.add(order)
    session.flush()
    session.add(OrderItem(
        restaurant_id=restaurant_id, order_id=order.id, menu_item_id=menu_id,
        quantity=quantity, sale_price=Decimal(price),
    ))
    session.flush()
    return order


def test_seed_summary_uses_real_query_and_preserves_database(dashboard_db):
    response, statements = read_summary(dashboard_db)
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": dashboard_db.restaurant_id, "currency": "USD",
        "timezone": "America/Los_Angeles", **DATES,
        "completed_order_count": 1, "sales_revenue": "27.00",
    }
    assert len(statements) == 2


def test_scoping_zero_missing_and_captured_prices(dashboard_db):
    db = dashboard_db
    with db.factory.begin() as session:
        for menu in session.scalars(select(MenuItem)):
            menu.price = Decimal("99")
            menu.is_active = False
        other = Restaurant(name="Other synthetic", currency="USD", timezone="UTC")
        empty = Restaurant(name="Empty synthetic", currency="USD", timezone="UTC")
        session.add_all([other, empty])
        session.flush()
        menu = MenuItem(
            restaurant_id=other.id, name="Other item", category="test",
            price=Decimal("999"), is_active=True,
        )
        session.add(menu)
        session.flush()
        add_sale(session, other.id, menu.id, datetime(2026, 1, 15, 18, tzinfo=timezone.utc), "999")
        other_id, empty_id = other.id, empty.id
    own, _ = read_summary(db)
    assert own.json()["sales_revenue"] == "27.00"
    other, _ = read_summary(db, restaurant_id=other_id)
    assert other.json()["sales_revenue"] == "999.00"
    empty, _ = read_summary(db, restaurant_id=empty_id)
    assert empty.status_code == 200
    assert (empty.json()["completed_order_count"], empty.json()["sales_revenue"]) == (0, "0.00")
    missing, statements = read_summary(db, restaurant_id=2147483647)
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Restaurant not found."}
    assert len(statements) == 1


def test_repeated_lines_zero_price_and_status_exclusions(dashboard_db):
    db = dashboard_db
    stamp = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)
    with db.factory.begin() as session:
        menu_id = session.scalar(select(MenuItem.id).limit(1))
        order = session.scalar(select(Order).where(Order.status == "completed"))
        session.add(OrderItem(
            restaurant_id=db.restaurant_id, order_id=order.id, menu_item_id=menu_id,
            quantity=3, sale_price=Decimal("0.10"),
        ))
        add_sale(session, db.restaurant_id, menu_id, stamp, "0.20")
        add_sale(session, db.restaurant_id, menu_id, stamp, "0")
        add_sale(session, db.restaurant_id, menu_id, stamp, "500", status="cancelled")
    response, _ = read_summary(db)
    assert response.status_code == 200
    assert (response.json()["completed_order_count"], response.json()["sales_revenue"]) == (3, "27.50")


@pytest.mark.parametrize(("day", "start", "end"), [
    ("2026-01-15", "2026-01-15T08:00:00+00:00", "2026-01-16T08:00:00+00:00"),
    ("2026-03-08", "2026-03-08T08:00:00+00:00", "2026-03-09T07:00:00+00:00"),
    ("2026-11-01", "2026-11-01T07:00:00+00:00", "2026-11-02T08:00:00+00:00"),
])
def test_local_midnight_and_dst_use_completion_date(dashboard_db, day, start, end):
    db = dashboard_db
    lower, upper = datetime.fromisoformat(start), datetime.fromisoformat(end)
    with db.factory.begin() as session:
        # Keep the seeded orders but exclude their completed status.
        for order in session.scalars(select(Order)):
            order.status = "cancelled"
        menu_id = session.scalar(select(MenuItem.id).limit(1))
        for stamp, price in [
            (lower - timedelta(microseconds=1), "1"),
            (lower, "0.20"), (upper - timedelta(microseconds=1), "0.30"),
            (upper, "2"),
        ]:
            add_sale(session, db.restaurant_id, menu_id, stamp, price)
    response, _ = read_summary(db, params={"start_date": day, "end_date": day})
    assert response.status_code == 200
    assert (response.json()["completed_order_count"], response.json()["sales_revenue"]) == (2, "0.50")


@pytest.mark.parametrize("problem", ["null_completion", "empty_order", "wrong_item", "wrong_menu", "timezone"])
def test_database_permitted_inconsistencies_fail_safely(dashboard_db, problem, caplog):
    db = dashboard_db
    with db.factory.begin() as session:
        order = session.scalar(select(Order).where(Order.status == "completed"))
        if problem == "null_completion":
            order.completed_at = None
        elif problem == "empty_order":
            session.execute(delete(OrderItem).where(OrderItem.order_id == order.id))
        elif problem == "timezone":
            session.get(Restaurant, db.restaurant_id).timezone = "invalid-private-zone"
        else:
            other = Restaurant(name="Other synthetic", currency="USD", timezone="UTC")
            session.add(other)
            session.flush()
            item = session.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
            if problem == "wrong_item":
                item.restaurant_id = other.id
            else:
                menu = MenuItem(
                    restaurant_id=other.id, name="Other menu", category="test", price=Decimal("1"),
                )
                session.add(menu)
                session.flush()
                item.menu_item_id = menu.id
    response, _ = read_summary(db)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load dashboard summary."}
    assert "DashboardSummaryConsistencyError" in caplog.text
    assert "invalid-private-zone" not in caplog.text + response.text
    if problem == "null_completion":
        # Unknown completion cannot be safely excluded even from a different period.
        outside, _ = read_summary(db, params={"start_date": "2025-01-01", "end_date": "2025-01-01"})
        assert outside.status_code == 500


def test_large_numeric_values_round_trip_exactly(dashboard_db):
    db = dashboard_db
    with db.factory.begin() as session:
        order = session.scalar(select(Order).where(Order.status == "completed"))
        for item in session.scalars(select(OrderItem).where(OrderItem.order_id == order.id)):
            item.quantity = 2147483647
            item.sale_price = Decimal("99999999.99")
    response, _ = read_summary(db)
    assert response.status_code == 200
    assert response.json()["sales_revenue"] == "429496729357050327.06"


@pytest.mark.parametrize("params", [
    {}, {**DATES, "start_date": "20260115"}, {**DATES, "period": "7d"},
    [*DATES.items(), ("start_date", "2026-01-15")],
])
def test_invalid_queries_do_not_execute_sql(dashboard_db, params):
    response, statements = read_summary(dashboard_db, params=params)
    assert response.status_code == 422
    assert not statements


def test_real_postgresql_error_is_sanitized_and_next_request_recovers(dashboard_db, caplog):
    db = dashboard_db

    def fail_query(connection, cursor, statement, parameters, context, executemany):
        if "FROM orders LEFT OUTER JOIN" in statement:
            # A real PostgreSQL error aborts this request's transaction.
            return "SELECT 1 / 0", {}
        return statement, parameters

    event.listen(db.engine, "before_cursor_execute", fail_query, retval=True)
    try:
        response, _ = read_summary(db)
    finally:
        event.remove(db.engine, "before_cursor_execute", fail_query)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to load dashboard summary."}
    assert "DataError" in caplog.text
    assert "division by zero" not in caplog.text + response.text
    assert "SELECT 1 / 0" not in caplog.text + response.text
    recovered, _ = read_summary(db)
    assert recovered.status_code == 200
    assert recovered.json()["sales_revenue"] == "27.00"
