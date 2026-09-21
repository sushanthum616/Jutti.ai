"""PostgreSQL seed checks; set RESTROPILOT_TEST_DATABASE_URL to a migrated scratch DB."""

import os
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import (
    Base, Expense, Ingredient, Inventory, MenuItem, Order, OrderItem,
    RecipeItem, Restaurant, User,
)
from app.seed import SeedConflictError, seed_demo


@pytest.fixture
def session():
    database_url = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Requires a migrated, isolated PostgreSQL seed-test database.")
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
            transaction = connection.begin()
            try:
                for table in Base.metadata.sorted_tables:
                    if connection.scalar(select(func.count()).select_from(table)):
                        pytest.fail("Seed tests require empty application tables.", pytrace=False)
                with Session(
                    bind=connection, join_transaction_mode="create_savepoint"
                ) as session:
                    yield session
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _snapshot(session):
    return {
        table.name: list(session.execute(select(table).order_by(table.c.id)).tuples())
        for table in Base.metadata.sorted_tables
    }


def test_seed_has_nine_entities_and_consistent_demo_values(session):
    with session.begin():
        assert seed_demo(session) is True
        expected_counts = {
            Restaurant: 1, User: 1, MenuItem: 2, Ingredient: 3, RecipeItem: 4,
            Inventory: 3, Order: 2, OrderItem: 3, Expense: 2,
        }
        for model, count in expected_counts.items():
            assert session.scalar(select(func.count()).select_from(model)) == count
        restaurant = session.scalar(select(Restaurant))
        assert restaurant.name == "RestroPilot Demo (Synthetic)"
        assert restaurant.created_at.utcoffset() is not None
        for model in expected_counts:
            if model is not Restaurant:
                assert set(session.scalars(select(model.restaurant_id))) == {restaurant.id}
        assert session.scalar(select(User.email)) == "manager@example.test"
        assert set(session.scalars(select(Ingredient.unit))) == {"grams"}
        assert set(session.scalars(select(Ingredient.unit_cost))) == {
            Decimal("0.0030"), Decimal("0.0060"), Decimal("0.0040"),
        }
        assert sum(session.scalars(select(Inventory.quantity_on_hand))) == Decimal("10000.0000")
        assert sum(session.scalars(select(Expense.amount))) == Decimal("115.50")
        completed = session.scalar(select(Order).where(Order.status == "completed"))
        assert completed.completed_at > completed.created_at
        lines = list(session.scalars(select(OrderItem).where(OrderItem.order_id == completed.id)))
        # Two bowls at their historical $11.50 price plus one $4 side.
        assert sum(line.quantity * line.sale_price for line in lines) == Decimal("27.00")
        bowl = session.scalar(select(MenuItem).where(MenuItem.name == "Rice and Chickpea Bowl"))
        assert bowl.price == Decimal("12.00")
        for order in session.scalars(select(Order)):
            assert session.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.order_id == order.id)) >= 1
            if order.status == "open":
                assert order.completed_at is None
                assert order.recorded_by_user_id is None


def test_repeat_does_not_insert_or_change_any_record(session):
    with session.begin():
        assert seed_demo(session) is True
        before = _snapshot(session)
    with session.begin():
        assert seed_demo(session) is False
        assert _snapshot(session) == before


def test_unrelated_data_is_preserved(session):
    with session.begin():
        session.add(Restaurant(name="Existing restaurant", currency="USD", timezone="UTC"))
    with pytest.raises(SeedConflictError), session.begin():
        seed_demo(session)
    with session.begin():
        assert session.scalar(select(Restaurant.name)) == "Existing restaurant"
        assert session.scalar(select(func.count()).select_from(User)) == 0


def test_partial_demo_is_not_repaired_or_overwritten(session):
    with session.begin():
        seed_demo(session)
        session.delete(session.scalar(select(Expense).where(Expense.category == "utilities")))
    with pytest.raises(SeedConflictError), session.begin():
        seed_demo(session)
    with session.begin():
        assert session.scalar(select(func.count()).select_from(Expense)) == 1


def test_changed_demo_value_is_preserved(session):
    with session.begin():
        seed_demo(session)
        session.scalar(select(MenuItem).where(MenuItem.name == "Rice Side")).price = Decimal("5.00")
    with pytest.raises(SeedConflictError), session.begin():
        seed_demo(session)
    with session.begin():
        assert session.scalar(select(MenuItem.price).where(MenuItem.name == "Rice Side")) == Decimal("5.00")


def test_failure_rolls_back_every_seed_record(session):
    def fail_before_expense(mapper, connection, target):
        raise RuntimeError("Simulated failure near the end of seeding")

    event.listen(Expense, "before_insert", fail_before_expense)
    try:
        with pytest.raises(RuntimeError, match="Simulated failure"), session.begin():
            seed_demo(session)
    finally:
        event.remove(Expense, "before_insert", fail_before_expense)
    with session.begin():
        assert all(not rows for rows in _snapshot(session).values())
