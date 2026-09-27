from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, MenuItem, RecipeItem
from app.schemas import InventoryShortageRequest, PlannedMenuItem
from app.services.inventory_shortage import (
    InventoryShortageConsistencyError,
    InventoryShortageMenuNotFoundError,
    calculate_inventory_shortages,
)


def menu(id=1):
    return MenuItem(id=id, restaurant_id=1, name="Bowl", category="Main",
                    price=Decimal("11.50"), is_active=True)


def ingredient(id=1, name="Rice", unit="grams"):
    return Ingredient(id=id, restaurant_id=1, name=name, unit=unit,
                      unit_cost=Decimal("0.0030"), is_active=True)


def recipe(id=1, menu_id=1, ingredient_id=1, quantity="150"):
    return RecipeItem(id=id, restaurant_id=1, menu_item_id=menu_id,
                      ingredient_id=ingredient_id, quantity_required=Decimal(quantity))


def inventory(id=1, ingredient_id=1, quantity="5000"):
    return Inventory(id=id, restaurant_id=1, ingredient_id=ingredient_id,
                     quantity_on_hand=Decimal(quantity),
                     updated_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc))


@pytest.fixture
def inputs():
    rice, chickpeas, tomato = ingredient(), ingredient(2, "Chickpeas"), ingredient(3, "Tomato")
    return {
        "restaurant_id": 1,
        "plan": InventoryShortageRequest(items=[
            {"menu_item_id": 1, "quantity": 40}, {"menu_item_id": 2, "quantity": 10},
        ]),
        "menu_items": [menu(2), menu()],
        "recipe_rows": [
            (recipe(3, ingredient_id=3, quantity="50"), tomato),
            (recipe(2, ingredient_id=2, quantity="100"), chickpeas),
            (recipe(), rice),
            (recipe(4, menu_id=2, quantity="100"), rice),
        ],
        "inventory_rows": [
            inventory(3, 3, "2000"), inventory(), inventory(2, 2, "3000"),
        ],
    }


def test_golden_case_combines_shared_ingredients_and_sorts_results(inputs):
    result = calculate_inventory_shortages(**{
        **inputs,
        **{key: iter(inputs[key]) for key in ["menu_items", "recipe_rows", "inventory_rows"]},
    })
    assert result.items == inputs["plan"].items
    assert result.restaurant_id == 1
    assert result.calculation_basis == "current_recipes_and_saved_stock"
    assert [(r.ingredient_id, r.name, r.unit, r.required_quantity,
             r.quantity_on_hand, r.shortage_quantity, r.status) for r in result.ingredients] == [
        (1, "Rice", "grams", Decimal("7000"), Decimal("5000"), Decimal("2000"), "shortage"),
        (2, "Chickpeas", "grams", Decimal("4000"), Decimal("3000"), Decimal("1000"), "shortage"),
        (3, "Tomato", "grams", Decimal("2000"), Decimal("2000"), Decimal("0"), "sufficient"),
    ]
    wire = result.model_dump(mode="json")
    assert [r["required_quantity"] for r in wire["ingredients"]] == ["7000.0000", "4000.0000", "2000.0000"]


def test_unknown_zero_exact_and_surplus_balances(inputs):
    inputs["inventory_rows"] = [inventory(quantity="0"), inventory(3, 3, "2500")]
    rows = calculate_inventory_shortages(**inputs).ingredients
    assert (rows[0].status, rows[0].shortage_quantity) == ("shortage", Decimal("7000"))
    assert rows[1].status == "unknown_stock"
    assert rows[1].required_quantity == Decimal("4000")
    assert rows[1].quantity_on_hand is rows[1].shortage_quantity is rows[1].stock_updated_at is None
    assert (rows[2].status, rows[2].shortage_quantity) == ("sufficient", Decimal("0"))
    inputs["inventory_rows"] = []
    assert all(r.status == "unknown_stock" for r in calculate_inventory_shortages(**inputs).ingredients)


def test_inactive_records_contribute_and_saved_timestamp_is_preserved_in_utc(inputs):
    for row in inputs["menu_items"]:
        row.is_active = False
    for _, row in inputs["recipe_rows"]:
        row.is_active = False
    inputs["inventory_rows"][1].updated_at = datetime.fromisoformat("2026-01-15T10:00:00-08:00")
    result = calculate_inventory_shortages(**inputs)
    assert result.ingredients[0].required_quantity == Decimal("7000")
    assert result.model_dump(mode="json")["ingredients"][0]["stock_updated_at"] == "2026-01-15T18:00:00Z"


def test_same_names_different_ids_and_units_are_not_combined(inputs):
    inputs["recipe_rows"][0][1].name = "Rice"
    inputs["recipe_rows"][0][1].unit = "pieces"
    result = calculate_inventory_shortages(**inputs)
    assert [(r.ingredient_id, r.name, r.unit) for r in result.ingredients] == [
        (1, "Rice", "grams"), (2, "Chickpeas", "grams"), (3, "Rice", "pieces"),
    ]


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_maximum_plan_is_exact_and_leaves_ambient_decimal_context_unchanged(precision):
    plan = InventoryShortageRequest(items=[
        {"menu_item_id": i, "quantity": 2147483647} for i in range(1, 101)
    ])
    recipes = [(recipe(i, i, quantity="99999999.9999"), ingredient()) for i in range(1, 101)]
    # Independent integer arithmetic in ten-thousandths, avoiding Decimal context.
    required_units = 100 * 2147483647 * 999999999999
    shortage_units = required_units - 1
    expected = lambda units: f"{units // 10000}.{units % 10000:04d}"
    with localcontext() as context:
        context.prec = precision
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.traps.copy(), context.flags.copy())
        result = calculate_inventory_shortages(
            1, plan, [menu(i) for i in range(1, 101)], recipes, [inventory(quantity="0.0001")],
        )
        wire = result.model_dump(mode="json")["ingredients"][0]
        assert wire["required_quantity"] == expected(required_units)
        assert wire["shortage_quantity"] == expected(shortage_units)
        assert (context.prec, context.traps, context.flags) == before


def test_fractional_recipes_accumulate_before_comparison():
    result = calculate_inventory_shortages(
        1, InventoryShortageRequest(items=[
            {"menu_item_id": 1, "quantity": 3}, {"menu_item_id": 2, "quantity": 7},
        ]),
        [menu(), menu(2)],
        [(recipe(quantity="0.1250"), ingredient()), (recipe(2, 2, quantity="0.0001"), ingredient())],
        [inventory(quantity="0.3756")],
    ).ingredients[0]
    assert result.required_quantity == Decimal("0.3757")
    assert result.shortage_quantity == Decimal("0.0001")


def test_missing_menu_has_distinct_safe_error(inputs):
    inputs["menu_items"].pop()
    with pytest.raises(InventoryShortageMenuNotFoundError) as error:
        calculate_inventory_shortages(**inputs)
    assert str(error.value) == ""


@pytest.mark.parametrize("kind", [
    "missing_recipe", "missing_ingredient", "wrong_ingredient_link",
    "wrong_menu_scope", "wrong_recipe_scope", "wrong_ingredient_scope", "wrong_stock_scope",
    "unexpected_menu", "unexpected_recipe", "unexpected_stock",
    "duplicate_menu", "duplicate_recipe", "duplicate_pair", "duplicate_recipe_id",
    "duplicate_stock", "duplicate_stock_id", "blank_unit", "conflicting_ingredient",
])
def test_incomplete_or_inconsistent_records_fail_without_partial_results(inputs, kind):
    recipes, stocks, menus = inputs["recipe_rows"], inputs["inventory_rows"], inputs["menu_items"]
    if kind == "missing_recipe":
        recipes.pop()  # Menu 2 now has no recipe.
    elif kind == "missing_ingredient":
        recipes[0] = (recipes[0][0], None)
    elif kind == "wrong_ingredient_link":
        recipes[0] = (recipes[0][0], ingredient(4))
    elif kind == "wrong_menu_scope":
        menus[0].restaurant_id = 2
    elif kind == "wrong_recipe_scope":
        recipes[0][0].restaurant_id = 2
    elif kind == "wrong_ingredient_scope":
        recipes[0][1].restaurant_id = 2
    elif kind == "wrong_stock_scope":
        stocks[0].restaurant_id = 2
    elif kind == "unexpected_menu":
        menus.append(menu(3))
    elif kind == "unexpected_recipe":
        recipes.append((recipe(5, 3), ingredient()))
    elif kind == "unexpected_stock":
        stocks.append(inventory(4, 4))
    elif kind == "duplicate_menu":
        menus.append(menu())
    elif kind == "duplicate_recipe":
        recipes.append(recipes[0])
    elif kind == "duplicate_pair":
        recipes.append((recipe(5, ingredient_id=3), ingredient(3, "Tomato")))
    elif kind == "duplicate_recipe_id":
        recipes.append((recipe(3, 2, ingredient_id=3), ingredient(3, "Tomato")))
    elif kind == "duplicate_stock":
        stocks.append(inventory(4))
    elif kind == "duplicate_stock_id":
        stocks[0].id = stocks[1].id
    elif kind == "blank_unit":
        recipes[0][1].unit = "  "
    elif kind == "conflicting_ingredient":
        recipes[-1] = (recipes[-1][0], ingredient(unit="kg"))
    with pytest.raises(InventoryShortageConsistencyError) as error:
        calculate_inventory_shortages(**inputs)
    assert str(error.value) == ""


@pytest.mark.parametrize("target", ["recipe", "stock"])
@pytest.mark.parametrize("quantity", [
    Decimal("-1"), Decimal("100000000"), Decimal("0.00001"),
    Decimal("NaN"), Decimal("Infinity"), 1.25, True,
])
def test_invalid_saved_quantities_are_rejected(inputs, target, quantity):
    if target == "recipe":
        inputs["recipe_rows"][0][0].quantity_required = quantity
    else:
        inputs["inventory_rows"][0].quantity_on_hand = quantity
    with pytest.raises(InventoryShortageConsistencyError):
        calculate_inventory_shortages(**inputs)


def test_zero_recipe_and_naive_stock_timestamp_are_rejected(inputs):
    inputs["recipe_rows"][0][0].quantity_required = Decimal("0")
    with pytest.raises(InventoryShortageConsistencyError):
        calculate_inventory_shortages(**inputs)
    inputs["recipe_rows"][0][0].quantity_required = Decimal("50")
    inputs["inventory_rows"][0].updated_at = datetime(2026, 1, 15)
    with pytest.raises(InventoryShortageConsistencyError):
        calculate_inventory_shortages(**inputs)


@pytest.mark.parametrize("restaurant_id", [0, True, "1", 2147483648])
def test_invalid_restaurant_identifier_fails(inputs, restaurant_id):
    inputs["restaurant_id"] = restaurant_id
    with pytest.raises(InventoryShortageConsistencyError):
        calculate_inventory_shortages(**inputs)


@pytest.mark.parametrize("items", [
    [], [PlannedMenuItem.model_construct(menu_item_id=1, quantity=0)],
    [PlannedMenuItem(menu_item_id=1, quantity=1)] * 2,
])
def test_constructed_invalid_plans_are_revalidated(inputs, items):
    inputs["plan"] = InventoryShortageRequest.model_construct(items=items)
    with pytest.raises(InventoryShortageConsistencyError):
        calculate_inventory_shortages(**inputs)


def test_inputs_unchanged_and_no_database_operations(inputs, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Pure calculation attempted database access")
    for method in ["execute", "flush", "commit", "add", "delete"]:
        monkeypatch.setattr(Session, method, forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    objects = inputs["menu_items"] + inputs["inventory_rows"]
    objects += [obj for row in inputs["recipe_rows"] for obj in row]
    before = [dict(vars(obj)) for obj in objects]
    before_plan = deepcopy(inputs["plan"].model_dump())
    first = calculate_inventory_shortages(**inputs)
    second = calculate_inventory_shortages(**inputs)
    assert first == second
    assert [dict(vars(obj)) for obj in objects] == before
    assert inputs["plan"].model_dump() == before_plan
