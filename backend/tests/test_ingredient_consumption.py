from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext

import pytest

from app.models import Ingredient, Order, OrderItem, RecipeItem, Restaurant
from app.schemas import DashboardSummaryQuery
from app.services.ingredient_consumption import (
    IngredientConsumptionConsistencyError,
    calculate_ingredient_consumption,
)


def order(id=1, *, restaurant_id=1, status="completed", completed="2026-01-15T18:30:00+00:00"):
    return Order(
        id=id, restaurant_id=restaurant_id, status=status,
        created_at=datetime(2026, 1, 14, tzinfo=timezone.utc),
        completed_at=datetime.fromisoformat(completed) if completed else None,
        recorded_by_user_id=None,
    )


def item(id=1, *, order_id=1, menu_id=1, quantity=1):
    return OrderItem(
        id=id, restaurant_id=1, order_id=order_id, menu_item_id=menu_id,
        quantity=quantity, sale_price=Decimal("11.50"),
    )


def recipe(id=1, *, menu_id=1, ingredient_id=1, quantity="150.0000"):
    return RecipeItem(
        id=id, restaurant_id=1, menu_item_id=menu_id,
        ingredient_id=ingredient_id, quantity_required=Decimal(quantity),
    )


def ingredient(id=1, *, name="Rice", unit="grams", active=True):
    return Ingredient(
        id=id, restaurant_id=1, name=name, unit=unit,
        unit_cost=Decimal("0.0030"), is_active=active,
    )


@pytest.fixture
def restaurant():
    return Restaurant(id=1, name="Synthetic restaurant", currency="USD", timezone="America/Los_Angeles")


@pytest.fixture
def period():
    return DashboardSummaryQuery(start_date="2026-01-15", end_date="2026-01-15")


def test_seed_golden_case_aggregates_shared_ingredients_and_excludes_open_order(restaurant, period):
    completed = order()
    rows = [
        (completed, item(quantity=2), 1),
        (completed, item(2, menu_id=2), 1),
        (order(2, status="open", completed=None), item(3, order_id=2), 1),
    ]
    recipes = [
        (recipe(3, ingredient_id=3, quantity="50"), ingredient(3, name="Tomato")),
        (recipe(2, ingredient_id=2, quantity="100"), ingredient(2, name="Chickpeas")),
        (recipe(), ingredient()),
        (recipe(4, menu_id=2, quantity="100"), ingredient()),
    ]
    result = calculate_ingredient_consumption(restaurant, period, iter(rows), iter(recipes))
    # 2 bowls plus 1 rice side: (2*150+100), (2*100), (2*50) grams.
    assert [(r.ingredient_id, r.name, r.unit, str(r.estimated_quantity)) for r in result] == [
        (1, "Rice", "grams", "400.0000"),
        (2, "Chickpeas", "grams", "200.0000"),
        (3, "Tomato", "grams", "100.0000"),
    ]
    assert all(isinstance(r.estimated_quantity, Decimal) for r in result)


def test_repeated_menu_lines_across_orders_each_contribute(restaurant, period):
    rows = [
        (order(), item(quantity=2), 1),
        (order(), item(2, quantity=3), 1),
        (order(2), item(3, order_id=2, quantity=4), 1),
    ]
    result = calculate_ingredient_consumption(
        restaurant, period, rows, [(recipe(quantity="0.1250"), ingredient(active=False))]
    )
    assert result[0].estimated_quantity == Decimal("1.1250")


def test_no_sales_and_excluded_orders_produce_empty_list(restaurant, period):
    rows = [
        (order(status="open", completed=None), None, None),
        (order(2, status="cancelled"), None, None),
        (order(3, restaurant_id=2, completed=None), None, None),
        (order(4, completed="2026-01-16T08:00:00+00:00"), None, None),
    ]
    assert calculate_ingredient_consumption(restaurant, period, [], []) == []
    assert calculate_ingredient_consumption(restaurant, period, rows, [(recipe(), ingredient())]) == []


@pytest.mark.parametrize(("completion", "included"), [
    ("2026-01-15T07:59:59.999999+00:00", False),
    ("2026-01-15T08:00:00+00:00", True),
    ("2026-01-16T07:59:59.999999+00:00", True),
    ("2026-01-16T08:00:00+00:00", False),
])
def test_local_completion_date_boundaries(restaurant, period, completion, included):
    result = calculate_ingredient_consumption(
        restaurant, period, [(order(completed=completion), item(), 1)],
        [(recipe(), ingredient())],
    )
    assert len(result) == int(included)


@pytest.mark.parametrize(("day", "instants"), [
    ("2026-03-08", [
        "2026-03-08T07:59:59+00:00", "2026-03-08T08:00:00+00:00",
        "2026-03-09T06:59:59+00:00", "2026-03-09T07:00:00+00:00",
    ]),
    ("2026-11-01", [
        "2026-11-01T06:59:59+00:00", "2026-11-01T07:00:00+00:00",
        "2026-11-02T07:59:59+00:00", "2026-11-02T08:00:00+00:00",
    ]),
])
def test_dst_windows_use_local_dates(restaurant, day, instants):
    period = DashboardSummaryQuery(start_date=day, end_date=day)
    rows = [(order(i, completed=stamp), item(i, order_id=i), 1) for i, stamp in enumerate(instants, 1)]
    result = calculate_ingredient_consumption(restaurant, period, rows, [(recipe(), ingredient())])
    assert result[0].estimated_quantity == Decimal("300.0000")


def test_fractional_timezone_and_inclusive_multi_day_window(restaurant):
    restaurant.timezone = "Asia/Kathmandu"
    period = DashboardSummaryQuery(start_date="2026-01-16", end_date="2026-01-17")
    rows = [
        (order(completed="2026-01-15T18:15:00+00:00"), item(), 1),
        (order(2, completed="2026-01-17T18:14:59+00:00"), item(2, order_id=2), 1),
        (order(3, completed="2026-01-17T18:15:00+00:00"), None, None),
    ]
    result = calculate_ingredient_consumption(restaurant, period, rows, [(recipe(), ingredient())])
    assert result[0].estimated_quantity == Decimal("300.0000")


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_large_exact_totals_are_independent_of_caller_decimal_context(restaurant, period, precision):
    rows = [(order(), item(i, quantity=2147483647), 1) for i in [1, 2]]
    rows.append((order(), item(3, menu_id=2), 1))
    recipes = [
        (recipe(quantity="99999999.9999"), ingredient()),
        (recipe(2, menu_id=2, quantity="0.0001"), ingredient()),
    ]
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.traps.copy(), context.flags.copy())
        result = calculate_ingredient_consumption(restaurant, period, rows, recipes)
        # Two max-size lines, plus one ten-thousandth: calculated using integer units.
        assert str(result[0].estimated_quantity) == "429496729399570503.2707"
        assert (context.prec, context.traps, context.flags) == before


def test_units_remain_separate_even_for_matching_names(restaurant, period):
    recipes = [
        (recipe(quantity="0.1250"), ingredient(unit="liters")),
        (recipe(2, ingredient_id=2, quantity="2"), ingredient(2, unit="pieces")),
    ]
    result = calculate_ingredient_consumption(restaurant, period, [(order(), item(), 1)], recipes)
    assert [(r.ingredient_id, r.unit, str(r.estimated_quantity)) for r in result] == [
        (1, "liters", "0.1250"), (2, "pieces", "2.0000"),
    ]


def test_recipe_change_changes_estimate_not_claimed_historical_consumption(restaurant, period):
    current_recipe = recipe()
    rows = [(order(), item(quantity=2), 1)]
    first = calculate_ingredient_consumption(restaurant, period, rows, [(current_recipe, ingredient())])
    current_recipe.quantity_required = Decimal("175")
    second = calculate_ingredient_consumption(restaurant, period, rows, [(current_recipe, ingredient())])
    assert first[0].estimated_quantity == Decimal("300.0000")
    assert second[0].estimated_quantity == Decimal("350.0000")


@pytest.mark.parametrize("bad_rows", [
    [(order(completed=None), item(), 1)],
    [(order(), None, None)],
    [(order(), item(), None)],
    [(order(), item(), 2)],
    [(order(), item(), True)],
    [(order(), item(order_id=2), 1)],
    [(order(), item(quantity=0), 1)],
    [(order(), item(quantity=-1), 1)],
    [(order(), item(quantity=True), 1)],
    [(order(), item(quantity=2147483648), 1)],
    [(order(), item(), 1), (order(), item(), 1)],
    [(order(), item(), 1), (order(completed="2026-01-15T19:00:00+00:00"), item(2), 1)],
])
def test_invalid_orders_and_links_fail_safely(restaurant, period, bad_rows):
    with pytest.raises(IngredientConsumptionConsistencyError) as error:
        calculate_ingredient_consumption(restaurant, period, bad_rows, [(recipe(), ingredient())])
    assert str(error.value) == ""


def test_wrong_item_restaurant_and_naive_completion_fail(restaurant, period):
    bad_item = item()
    bad_item.restaurant_id = 2
    bad_order = order()
    bad_order.completed_at = datetime(2026, 1, 15, 18, 30)
    for rows in [[(order(), bad_item, 1)], [(bad_order, item(), 1)]]:
        with pytest.raises(IngredientConsumptionConsistencyError):
            calculate_ingredient_consumption(restaurant, period, rows, [(recipe(), ingredient())])


def test_missing_recipe_for_one_sold_menu_rejects_whole_result(restaurant, period):
    rows = [(order(), item(), 1), (order(), item(2, menu_id=2), 1)]
    with pytest.raises(IngredientConsumptionConsistencyError):
        calculate_ingredient_consumption(restaurant, period, rows, [(recipe(), ingredient())])


@pytest.mark.parametrize("bad_recipes", [
    [],
    [(recipe(), None)],
    [(recipe(), ingredient(2))],
    [(recipe(), ingredient(unit="   "))],
    [(recipe(quantity="0"), ingredient())],
    [(recipe(quantity="-1"), ingredient())],
    [(recipe(quantity="0.00001"), ingredient())],
    [(recipe(quantity="100000000"), ingredient())],
    [(recipe(quantity="NaN"), ingredient())],
    [(recipe(quantity="Infinity"), ingredient())],
    [(recipe(), ingredient()), (recipe(), ingredient())],
    [(recipe(), ingredient()), (recipe(2), ingredient())],
    [(recipe(), ingredient()), (recipe(ingredient_id=2), ingredient(2))],
])
def test_invalid_recipes_fail_without_partial_usage(restaurant, period, bad_recipes):
    with pytest.raises(IngredientConsumptionConsistencyError) as error:
        calculate_ingredient_consumption(restaurant, period, [(order(), item(), 1)], bad_recipes)
    assert str(error.value) == ""


@pytest.mark.parametrize("bad_side", ["recipe", "ingredient"])
def test_recipe_and_ingredient_must_belong_to_restaurant(restaurant, period, bad_side):
    r, i = recipe(), ingredient()
    setattr(r if bad_side == "recipe" else i, "restaurant_id", 2)
    with pytest.raises(IngredientConsumptionConsistencyError):
        calculate_ingredient_consumption(restaurant, period, [(order(), item(), 1)], [(r, i)])


def test_conflicting_units_for_shared_ingredient_fail(restaurant, period):
    rows = [(order(), item(), 1), (order(), item(2, menu_id=2), 1)]
    recipes = [(recipe(), ingredient()), (recipe(2, menu_id=2), ingredient(unit="kg"))]
    with pytest.raises(IngredientConsumptionConsistencyError):
        calculate_ingredient_consumption(restaurant, period, rows, recipes)


@pytest.mark.parametrize(("field", "value"), [
    ("id", 0), ("id", True), ("timezone", "Unknown/Zone"),
])
def test_invalid_context_fails_even_without_sales(restaurant, period, field, value):
    setattr(restaurant, field, value)
    with pytest.raises(IngredientConsumptionConsistencyError):
        calculate_ingredient_consumption(restaurant, period, [], [])


def test_loaded_inputs_are_unchanged_and_no_inventory_object_is_required(restaurant, period):
    o, i, r, ing = order(), item(), recipe(), ingredient()
    objects = [restaurant, o, i, r, ing]
    before = [dict(vars(obj)) for obj in objects]
    before_period = period.model_dump()
    calculate_ingredient_consumption(restaurant, period, [(o, i, 1)], [(r, ing)])
    assert [dict(vars(obj)) for obj in objects] == before
    assert period.model_dump() == before_period
