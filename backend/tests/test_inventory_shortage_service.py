"""Database-free service checks and PostgreSQL SQL compilation, not live execution."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.models import Ingredient, Inventory, MenuItem, RecipeItem, Restaurant
from app.repositories.inventory_shortage import (
    get_shortage_inventory_rows, get_shortage_menu_items, get_shortage_recipe_rows,
)
from app.schemas import InventoryShortageRequest, PlannedMenuItem
from app.services.inventory_shortage import (
    InventoryShortageConsistencyError, InventoryShortageMenuNotFoundError,
    get_inventory_shortages,
)


class ReadSession:
    """A read-only double; unexpected writes and lifecycle calls fail immediately."""

    def __init__(self, restaurant, menus=(), recipes=(), inventory=(), failure=None):
        self.restaurant = restaurant
        self.rows = [list(menus), list(recipes), list(inventory)]
        self.failure = failure
        self.lookups = []
        self.statements = []
        self.autoflush_disabled = False

    @property
    @contextmanager
    def no_autoflush(self):
        assert not self.autoflush_disabled
        self.autoflush_disabled = True
        try:
            yield
        finally:
            self.autoflush_disabled = False

    def get(self, model, identifier):
        assert self.autoflush_disabled and model is Restaurant
        self.lookups.append(identifier)
        if self.failure == "lookup":
            raise SQLAlchemyError("simulated lookup failure")
        return self.restaurant

    def _read(self, statement, method):
        assert self.autoflush_disabled and statement.is_select
        index = len(self.statements)
        assert index < 3
        assert method == ["scalars", "execute", "scalars"][index]
        self.statements.append(statement)
        if self.failure == ["menus", "recipes", "inventory"][index]:
            raise SQLAlchemyError("simulated read failure")
        return iter(self.rows[index])

    def scalars(self, statement):
        return self._read(statement, "scalars")

    def execute(self, statement):
        return self._read(statement, "execute")


@pytest.fixture
def plan():
    return InventoryShortageRequest(items=[
        {"menu_item_id": 2, "quantity": 10}, {"menu_item_id": 1, "quantity": 40},
    ])


@pytest.fixture
def records():
    restaurant = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
    menus = [
        MenuItem(id=i, restaurant_id=1, name="Menu", category="Main",
                 price=Decimal("4.00"), is_active=False)
        for i in [1, 2]
    ]
    ingredients = {
        i: Ingredient(id=i, restaurant_id=1, name=name, unit="grams",
                      unit_cost=Decimal("0.0030"), is_active=False)
        for i, name in [(1, "Rice"), (2, "Chickpeas"), (3, "Tomato")]
    }
    recipes = [
        (RecipeItem(id=i, restaurant_id=1, menu_item_id=menu_id,
                    ingredient_id=ingredient_id, quantity_required=Decimal(amount)),
         ingredients[ingredient_id])
        for i, menu_id, ingredient_id, amount in [
            (1, 1, 1, "150"), (2, 1, 2, "100"), (3, 1, 3, "50"), (4, 2, 1, "100"),
        ]
    ]
    stock = [
        Inventory(id=i, restaurant_id=1, ingredient_id=i, quantity_on_hand=Decimal(amount),
                  updated_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc))
        for i, amount in [(1, "5000"), (2, "3000"), (3, "2000")]
    ]
    return restaurant, menus, recipes, stock


@pytest.mark.parametrize("restaurant_id", [1, 7, 2147483647])
@pytest.mark.parametrize("repository", [
    get_shortage_menu_items, get_shortage_recipe_rows, get_shortage_inventory_rows,
])
def test_queries_scope_selected_parent_menus_without_hiding_bad_children(repository, restaurant_id):
    class CaptureSession:
        def execute(self, statement):
            self.statement = statement
            return []
        scalars = execute

    session = CaptureSession()
    assert repository(session, restaurant_id, [9, 3]) == []
    assert session.statement.is_select
    compiled = session.statement.compile(dialect=postgresql.dialect())
    sql = " ".join(str(compiled).split())
    params = list(compiled.params.values())
    assert restaurant_id in params and [9, 3] in params and len(params) == 2
    filters = sql.split(" WHERE ", 1)[1]
    assert "menu_items.restaurant_id =" in filters
    assert "menu_items.id IN (" in filters
    assert "recipe_items.restaurant_id" not in filters
    assert "ingredients.restaurant_id" not in filters
    assert "inventory.restaurant_id" not in filters
    assert "is_active" not in filters
    assert all(word not in sql for word in ["LIMIT", "GROUP BY", "FOR UPDATE", "orders"])
    if repository is get_shortage_recipe_rows:
        assert "LEFT OUTER JOIN ingredients ON ingredients.id = recipe_items.ingredient_id" in sql
        assert sql.endswith("ORDER BY recipe_items.menu_item_id, recipe_items.id")
    elif repository is get_shortage_inventory_rows:
        assert "inventory.ingredient_id IN (SELECT recipe_items.ingredient_id" in sql
        assert " JOIN " not in sql  # Shared recipe ingredients must not multiply stock.
        assert sql.endswith("ORDER BY inventory.ingredient_id, inventory.id")
    else:
        assert sql.endswith("ORDER BY menu_items.id")


@pytest.mark.parametrize("repository,index", [
    (get_shortage_menu_items, 1), (get_shortage_recipe_rows, 2), (get_shortage_inventory_rows, 3),
])
def test_repository_preserves_duplicate_rows_and_missing_ingredient_links(repository, index, records):
    rows = list(records[index])
    rows.append(rows[0])
    if index == 2:
        rows.append((rows[0][0], None))

    class SuppliedRows:
        def execute(self, statement):
            return iter(rows)
        scalars = execute

    assert repository(SuppliedRows(), 1, [1, 2]) == rows


def test_missing_restaurant_returns_none_without_child_queries(plan):
    session = ReadSession(None)
    assert get_inventory_shortages(session, 99, plan) is None
    assert session.lookups == [99] and session.statements == []
    assert not session.autoflush_disabled


def test_repositories_and_calculator_produce_golden_result_without_mutation(records, plan):
    restaurant, menus, recipes, stock = records
    objects = [restaurant, *menus, *stock, *(r for pair in recipes for r in pair)]
    before = [dict(vars(row)) for row in objects]
    before_plan = plan.model_dump()
    session = ReadSession(*records)
    result = get_inventory_shortages(session, 1, plan)
    assert result.restaurant_id == 1 and result.items == plan.items
    assert [(r.name, r.required_quantity, r.shortage_quantity, r.status) for r in result.ingredients] == [
        ("Rice", Decimal("7000"), Decimal("2000"), "shortage"),
        ("Chickpeas", Decimal("4000"), Decimal("1000"), "shortage"),
        ("Tomato", Decimal("2000"), Decimal("0"), "sufficient"),
    ]
    assert [dict(vars(row)) for row in objects] == before
    assert plan.model_dump() == before_plan
    assert session.lookups == [1] and len(session.statements) == 3
    assert not session.autoflush_disabled


def test_unknown_stock_is_not_zero_and_known_zero_remains_shortage(records, plan):
    restaurant, menus, recipes, stock = records
    stock[0].quantity_on_hand = Decimal("0")
    session = ReadSession(restaurant, menus, recipes, stock[:1])
    result = get_inventory_shortages(session, 1, plan)
    assert result.ingredients[0].shortage_quantity == Decimal("7000")
    assert result.ingredients[0].status == "shortage"
    for row in result.ingredients[1:]:
        assert row.status == "unknown_stock"
        assert row.shortage_quantity is row.quantity_on_hand is row.stock_updated_at is None


@pytest.mark.parametrize("missing", [1, 2])
def test_missing_any_planned_menu_is_not_a_partial_preview(records, plan, missing):
    restaurant, menus, recipes, stock = records
    session = ReadSession(restaurant, menus[:-missing], recipes, stock)
    with pytest.raises(InventoryShortageMenuNotFoundError) as error:
        get_inventory_shortages(session, 1, plan)
    assert str(error.value) == ""
    assert not session.autoflush_disabled


@pytest.mark.parametrize("problem", [
    "restaurant_mismatch", "wrong_menu_scope", "wrong_recipe_scope", "wrong_ingredient_scope",
    "wrong_stock_scope", "missing_recipe", "missing_ingredient", "duplicate_menu",
    "duplicate_recipe", "duplicate_stock", "negative_stock", "naive_stock_timestamp",
])
def test_corrupt_loaded_data_fails_without_partial_preview(records, plan, problem):
    restaurant, menus, recipes, stock = records
    if problem == "restaurant_mismatch":
        restaurant.id = 2
    elif problem == "wrong_menu_scope":
        menus[0].restaurant_id = 2
    elif problem == "wrong_recipe_scope":
        recipes[0][0].restaurant_id = 2
    elif problem == "wrong_ingredient_scope":
        recipes[0][1].restaurant_id = 2
    elif problem == "wrong_stock_scope":
        stock[0].restaurant_id = 2
    elif problem == "missing_recipe":
        recipes.pop()
    elif problem == "missing_ingredient":
        recipes[0] = (recipes[0][0], None)
    elif problem == "duplicate_menu":
        menus.append(menus[0])
    elif problem == "duplicate_recipe":
        recipes.append(recipes[0])
    elif problem == "duplicate_stock":
        stock.append(stock[0])
    elif problem == "negative_stock":
        stock[0].quantity_on_hand = Decimal("-1")
    elif problem == "naive_stock_timestamp":
        stock[0].updated_at = datetime(2026, 1, 15)
    session = ReadSession(*records)
    with pytest.raises(InventoryShortageConsistencyError) as error:
        get_inventory_shortages(session, 1, plan)
    assert str(error.value) == ""
    assert not session.autoflush_disabled


@pytest.mark.parametrize("failure", ["lookup", "menus", "recipes", "inventory"])
def test_database_errors_propagate_instead_of_becoming_missing_stock(records, plan, failure):
    session = ReadSession(*records, failure=failure)
    with pytest.raises(SQLAlchemyError):
        get_inventory_shortages(session, 1, plan)
    assert len(session.statements) == {"lookup": 0, "menus": 1, "recipes": 2, "inventory": 3}[failure]
    assert not session.autoflush_disabled


@pytest.mark.parametrize("restaurant_id", [0, True, "1", 2147483648])
def test_invalid_identifier_is_rejected_before_database_access(records, plan, restaurant_id):
    session = ReadSession(*records)
    with pytest.raises(InventoryShortageConsistencyError):
        get_inventory_shortages(session, restaurant_id, plan)
    assert not session.lookups and not session.statements


@pytest.mark.parametrize("items", [
    [], [PlannedMenuItem.model_construct(menu_item_id=1, quantity=0)],
    [PlannedMenuItem(menu_item_id=1, quantity=1)] * 2,
])
def test_invalid_constructed_plan_is_rejected_before_database_access(records, items):
    session = ReadSession(*records)
    plan = InventoryShortageRequest.model_construct(items=items)
    with pytest.raises(InventoryShortageConsistencyError):
        get_inventory_shortages(session, 1, plan)
    assert not session.lookups and not session.statements


def test_maximum_plan_still_uses_three_bulk_queries(records):
    restaurant, _, _, stock = records
    ingredient = Ingredient(id=1, restaurant_id=1, name="Rice", unit="grams",
                            unit_cost=Decimal("0.003"), is_active=True)
    menus = [MenuItem(id=i, restaurant_id=1, name="Menu", category="Main",
                      price=Decimal("1"), is_active=True) for i in range(1, 101)]
    recipes = [(RecipeItem(id=i, restaurant_id=1, menu_item_id=i, ingredient_id=1,
                           quantity_required=Decimal("1")), ingredient) for i in range(1, 101)]
    plan = InventoryShortageRequest(items=[{"menu_item_id": i, "quantity": 1} for i in range(1, 101)])
    session = ReadSession(restaurant, menus, recipes, stock[:1])
    result = get_inventory_shortages(session, 1, plan)
    assert len(result.ingredients) == 1
    assert result.ingredients[0].required_quantity == Decimal("100")
    assert len(session.statements) == 3 and session.lookups == [1]
