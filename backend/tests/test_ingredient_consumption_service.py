"""Database-free orchestration and PostgreSQL compilation, not live SQL execution."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.models import Ingredient, Order, OrderItem, RecipeItem, Restaurant
from app.repositories.ingredient_consumption import get_consumption_recipe_rows
from app.schemas import DashboardSummaryQuery
from app.services.ingredient_consumption import (
    IngredientConsumptionConsistencyError,
    get_ingredient_consumption,
)


class ReadSession:
    """No write methods: an accidental add/flush/commit fails immediately."""

    def __init__(self, restaurant, orders=(), recipes=(), failure=None):
        self.restaurant = restaurant
        self.orders = list(orders)
        self.recipes = list(recipes)
        self.failure = failure
        self.lookups = []
        self.statements = []
        self.autoflush_disabled = False

    @property
    @contextmanager
    def no_autoflush(self):
        self.autoflush_disabled = True
        try:
            yield
        finally:
            self.autoflush_disabled = False

    def get(self, model, identifier):
        assert self.autoflush_disabled
        assert model is Restaurant
        self.lookups.append(identifier)
        if self.failure == "lookup":
            raise SQLAlchemyError("simulated lookup failure")
        return self.restaurant

    def execute(self, statement):
        assert self.autoflush_disabled
        assert statement.is_select
        self.statements.append(statement)
        if len(self.statements) == 1:
            if self.failure == "orders":
                raise SQLAlchemyError("simulated order read failure")
            return iter(self.orders)
        assert len(self.statements) == 2
        if self.failure == "recipes":
            raise SQLAlchemyError("simulated recipe read failure")
        return iter(self.recipes)


@pytest.fixture
def period():
    return DashboardSummaryQuery(start_date="2026-01-15", end_date="2026-01-15")


@pytest.fixture
def records():
    restaurant = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
    stamp = datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc)
    order = Order(
        id=1, restaurant_id=1, status="completed", created_at=stamp,
        completed_at=stamp, recorded_by_user_id=None,
    )
    items = [
        OrderItem(id=1, restaurant_id=1, order_id=1, menu_item_id=1, quantity=2, sale_price=Decimal("11.50")),
        OrderItem(id=2, restaurant_id=1, order_id=1, menu_item_id=2, quantity=1, sale_price=Decimal("4.00")),
    ]
    ingredients = [
        Ingredient(id=i, restaurant_id=1, name=name, unit="grams",
                   unit_cost=Decimal("0.0030"), is_active=True)
        for i, name in [(1, "Rice"), (2, "Chickpeas"), (3, "Tomato")]
    ]
    recipes = [
        (RecipeItem(id=i, restaurant_id=1, menu_item_id=menu_id,
                    ingredient_id=ingredient_id, quantity_required=Decimal(amount)),
         ingredients[ingredient_id - 1])
        for i, menu_id, ingredient_id, amount in [
            (1, 1, 1, "150"), (2, 1, 2, "100"), (3, 1, 3, "50"), (4, 2, 1, "100")
        ]
    ]
    return restaurant, [(order, item, 1) for item in items], recipes


@pytest.mark.parametrize("restaurant_id", [1, 7, 2147483647])
def test_recipe_query_scopes_parent_and_preserves_bad_children(restaurant_id):
    class CaptureSession:
        def execute(self, statement):
            self.statement = statement
            return []

    session = CaptureSession()
    assert get_consumption_recipe_rows(session, restaurant_id) == []
    statement = session.statement
    assert statement.is_select
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = " ".join(str(compiled).split())
    # These checks protect data completeness; compilation is not runtime proof.
    assert "LEFT OUTER JOIN ingredients ON ingredients.id = recipe_items.ingredient_id" in sql
    assert "recipe_items.menu_item_id IN (SELECT order_items.menu_item_id" in sql
    assert "JOIN orders ON orders.id = order_items.order_id" in sql
    assert set(compiled.params.values()) == {restaurant_id, "completed"}
    filters = sql.split(" WHERE ", 1)[1]
    assert "orders.restaurant_id =" in filters and "orders.status =" in filters
    assert "recipe_items.restaurant_id" not in filters
    assert "ingredients.restaurant_id" not in filters
    assert "order_items.restaurant_id" not in filters
    assert "completed_at" not in filters and "is_active" not in filters
    assert "LIMIT" not in sql and "GROUP BY" not in sql
    assert sql.endswith("ORDER BY recipe_items.menu_item_id, recipe_items.id")


def test_recipe_repository_preserves_missing_links_and_duplicate_rows(records):
    _, _, recipes = records
    bad = (recipes[0][0], None)
    rows = [*recipes, bad, recipes[0]]

    class SuppliedRows:
        def execute(self, statement):
            return iter(rows)

    assert get_consumption_recipe_rows(SuppliedRows(), 1) == rows


def test_missing_restaurant_short_circuits_without_order_or_recipe_queries(period):
    session = ReadSession(None)
    assert get_ingredient_consumption(session, 99, period) is None
    assert session.lookups == [99]
    assert session.statements == []
    assert not session.autoflush_disabled


def test_no_completed_orders_returns_empty_not_missing_and_skips_recipe_query(records, period):
    restaurant, _, _ = records
    session = ReadSession(restaurant)
    assert get_ingredient_consumption(session, 1, period).ingredients == []
    assert session.lookups == [1]
    assert len(session.statements) == 1
    assert not session.autoflush_disabled


def test_real_repository_and_calculator_produce_seed_totals_without_mutation(records, period):
    restaurant, orders, recipes = records
    session = ReadSession(restaurant, orders, recipes)
    objects = [restaurant, *(row[0] for row in orders), *(row[1] for row in orders),
               *(row[0] for row in recipes), *(row[1] for row in recipes)]
    before = [dict(vars(row)) for row in objects]
    result = get_ingredient_consumption(session, 1, period)
    assert [(r.name, r.unit, str(r.estimated_quantity)) for r in result.ingredients] == [
        ("Rice", "grams", "400.0000"),
        ("Chickpeas", "grams", "200.0000"),
        ("Tomato", "grams", "100.0000"),
    ]
    assert [dict(vars(row)) for row in objects] == before
    assert session.lookups == [1]
    assert len(session.statements) == 2
    assert not session.autoflush_disabled


def test_recipe_query_count_does_not_grow_per_order_or_line(records, period):
    restaurant, orders, recipes = records
    first = orders[0][0]
    for i in range(3, 23):
        orders.append((first, OrderItem(
            id=i, restaurant_id=1, order_id=1, menu_item_id=1,
            quantity=1, sale_price=Decimal("11.50"),
        ), 1))
    session = ReadSession(restaurant, orders, recipes)
    result = get_ingredient_consumption(session, 1, period)
    assert [r.estimated_quantity for r in result.ingredients] == [
        Decimal("3400"), Decimal("2200"), Decimal("1100"),
    ]
    assert len(session.statements) == 2


def test_local_period_selection_remains_in_calculator(records, period):
    restaurant, orders, recipes = records
    orders[0][0].completed_at = datetime(2026, 1, 16, 8, tzinfo=timezone.utc)
    # A missing recipe outside the reporting period is not a partial in-period result.
    session = ReadSession(restaurant, orders, [])
    assert get_ingredient_consumption(session, 1, period).ingredients == []
    assert len(session.statements) == 2


@pytest.mark.parametrize("problem", [
    "null_completion", "empty_order", "wrong_item_restaurant", "missing_menu",
    "wrong_menu_restaurant", "missing_recipe", "missing_ingredient",
    "wrong_recipe_restaurant", "wrong_ingredient_restaurant", "duplicate_recipe",
])
def test_corrupt_data_is_not_hidden_or_returned_as_partial_usage(records, period, problem):
    restaurant, orders, recipes = records
    order, item, _ = orders[0]
    if problem == "null_completion":
        order.completed_at = None
    elif problem == "empty_order":
        orders = [(order, None, None)]
    elif problem == "wrong_item_restaurant":
        item.restaurant_id = 2
    elif problem == "missing_menu":
        orders[0] = (order, item, None)
    elif problem == "wrong_menu_restaurant":
        orders[0] = (order, item, 2)
    elif problem == "missing_recipe":
        recipes = recipes[:3]  # Menu 2 still has a sold line, but no recipe.
    elif problem == "missing_ingredient":
        recipes[0] = (recipes[0][0], None)
    elif problem == "wrong_recipe_restaurant":
        recipes[0][0].restaurant_id = 2
    elif problem == "wrong_ingredient_restaurant":
        recipes[0][1].restaurant_id = 2
    elif problem == "duplicate_recipe":
        recipes.append(recipes[0])
    session = ReadSession(restaurant, orders, recipes)
    with pytest.raises(IngredientConsumptionConsistencyError) as error:
        get_ingredient_consumption(session, 1, period)
    assert str(error.value) == ""
    assert not session.autoflush_disabled


@pytest.mark.parametrize("failure", ["lookup", "orders", "recipes"])
def test_database_errors_propagate_instead_of_looking_like_zero_usage(records, period, failure):
    restaurant, orders, recipes = records
    session = ReadSession(restaurant, orders, recipes, failure=failure)
    with pytest.raises(SQLAlchemyError):
        get_ingredient_consumption(session, 1, period)
    assert not session.autoflush_disabled
    assert len(session.statements) == {"lookup": 0, "orders": 1, "recipes": 2}[failure]
    assert get_ingredient_consumption(ReadSession(restaurant), 1, period).ingredients == []


def test_invalid_context_is_checked_even_with_no_orders(records, period):
    restaurant, _, _ = records
    restaurant.timezone = "Unknown/Zone"
    session = ReadSession(restaurant)
    with pytest.raises(IngredientConsumptionConsistencyError):
        get_ingredient_consumption(session, 1, period)
    assert not session.autoflush_disabled
