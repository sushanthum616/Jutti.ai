"""Pure completion arithmetic: fully loaded records, never a database."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.schemas import OrderItemRead
from app.services.order_completion import OrderCompletionError, calculate_order_requirements


def menu(id=1):
    return dict(id=id, restaurant_id=1, name="Bowl", category="main",
                price=Decimal("12.00"), is_active=True)


def ingredient(id=1, name="Rice", unit="grams"):
    return dict(id=id, restaurant_id=1, name=name, unit=unit,
                unit_cost=Decimal("0.0030"), is_active=True)


def recipe(id=1, menu_id=1, ingredient_id=1, quantity="150"):
    return dict(id=id, restaurant_id=1, menu_item_id=menu_id,
                ingredient_id=ingredient_id, quantity_required=Decimal(quantity))


def line(id=1, menu_id=1, quantity=2):
    return dict(id=id, restaurant_id=1, order_id=10, menu_item_id=menu_id,
                quantity=quantity, sale_price=Decimal("11.50"))


@pytest.fixture
def inputs():
    rice, chickpeas, tomato = ingredient(), ingredient(2, "Chickpeas"), ingredient(3, "Tomato")
    return {
        "restaurant_id": 1,
        "order": dict(id=10, restaurant_id=1, status="open",
                      created_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
                      completed_at=None, recorded_by_user_id=None),
        "order_items": [line(), line(2, 2, 1)],
        "menu_items": [menu(2), menu()],
        "recipe_rows": [
            (recipe(3, ingredient_id=3, quantity="50"), tomato),
            (recipe(), rice),
            (recipe(2, ingredient_id=2, quantity="100"), chickpeas),
            (recipe(4, 2, quantity="100"), rice),
        ],
    }


def test_golden_requirements_are_sorted_exact_and_immutable(inputs):
    result = calculate_order_requirements(**{
        **inputs, **{key: iter(inputs[key]) for key in ["order_items", "menu_items", "recipe_rows"]},
    })
    assert [(r.ingredient_id, r.unit, str(r.quantity_required)) for r in result] == [
        (1, "grams", "400.0000"), (2, "grams", "200.0000"), (3, "grams", "100.0000"),
    ]
    assert isinstance(result, tuple)
    with pytest.raises(FrozenInstanceError):
        result[0].unit = "kg"


def test_repeated_menu_lines_are_aggregated_not_rejected(inputs):
    inputs["order_items"].append(line(3, 1, 1))
    result = calculate_order_requirements(**inputs)
    assert [r.quantity_required for r in result] == [Decimal("550"), Decimal("300"), Decimal("150")]


def test_same_names_and_different_units_remain_distinct(inputs):
    inputs["recipe_rows"][0][1].update(name="Rice", unit="pieces")
    result = calculate_order_requirements(**inputs)
    assert [(r.ingredient_id, r.unit) for r in result] == [(1, "grams"), (2, "grams"), (3, "pieces")]


def test_saved_sale_prices_do_not_change_requirements(inputs):
    expected = calculate_order_requirements(**inputs)
    inputs["order_items"][0]["sale_price"] = Decimal("0")
    inputs["menu_items"][0]["price"] = Decimal("99999999.99")
    assert calculate_order_requirements(**inputs) == expected


@pytest.mark.parametrize("status", ["completed", "cancelled", "unknown"])
def test_only_open_orders_are_eligible(inputs, status):
    inputs["order"]["status"] = status
    with pytest.raises(OrderCompletionError):
        calculate_order_requirements(**inputs)


def test_open_order_with_completion_time_is_rejected(inputs):
    inputs["order"]["completed_at"] = inputs["order"]["created_at"]
    with pytest.raises(OrderCompletionError, match="order_not_open"):
        calculate_order_requirements(**inputs)


@pytest.mark.parametrize("case,code", [
    ("empty", "empty_order"), ("order_scope", "order_scope_mismatch"),
    ("line_scope", "order_items_inconsistent"), ("line_parent", "order_items_inconsistent"),
    ("duplicate_line", "order_items_inconsistent"), ("missing_menu", "menu_not_found"),
    ("menu_scope", "menu_items_inconsistent"), ("extra_menu", "menu_items_inconsistent"),
    ("duplicate_menu", "menu_items_inconsistent"), ("inactive_menu", "menu_inactive"),
    ("missing_recipe", "recipe_incomplete"), ("missing_ingredient", "ingredient_not_found"),
    ("recipe_scope", "recipe_data_inconsistent"), ("ingredient_scope", "recipe_data_inconsistent"),
    ("ingredient_link", "recipe_data_inconsistent"), ("extra_recipe", "recipe_data_inconsistent"),
    ("duplicate_recipe", "recipe_data_inconsistent"), ("duplicate_pair", "recipe_data_inconsistent"),
    ("duplicate_recipe_id", "recipe_data_inconsistent"), ("blank_unit", "recipe_data_inconsistent"),
    ("conflicting_ingredient", "recipe_data_inconsistent"), ("inactive_ingredient", "ingredient_inactive"),
])
def test_invalid_relations_reject_whole_calculation(inputs, case, code):
    rows = inputs["recipe_rows"]
    if case == "empty": inputs["order_items"] = []
    elif case == "order_scope": inputs["order"]["restaurant_id"] = 2
    elif case == "line_scope": inputs["order_items"][0]["restaurant_id"] = 2
    elif case == "line_parent": inputs["order_items"][0]["order_id"] = 11
    elif case == "duplicate_line": inputs["order_items"].append(inputs["order_items"][0])
    elif case == "missing_menu": inputs["menu_items"].pop()
    elif case == "menu_scope": inputs["menu_items"][0]["restaurant_id"] = 2
    elif case == "extra_menu": inputs["menu_items"].append(menu(3))
    elif case == "duplicate_menu": inputs["menu_items"].append(menu())
    elif case == "inactive_menu": inputs["menu_items"][0]["is_active"] = False
    elif case == "missing_recipe": rows.pop()
    elif case == "missing_ingredient": rows[0] = (rows[0][0], None)
    elif case == "recipe_scope": rows[0][0]["restaurant_id"] = 2
    elif case == "ingredient_scope": rows[0][1]["restaurant_id"] = 2
    elif case == "ingredient_link": rows[0] = (rows[0][0], ingredient(4))
    elif case == "extra_recipe": rows.append((recipe(5, 3), ingredient()))
    elif case == "duplicate_recipe": rows.append(rows[0])
    elif case == "duplicate_pair": rows.append((recipe(5), ingredient()))
    elif case == "duplicate_recipe_id": rows.append((recipe(3, 2, 3), ingredient(3, "Tomato")))
    elif case == "blank_unit": rows[0][1]["unit"] = " \t"
    elif case == "conflicting_ingredient": rows[-1] = (rows[-1][0], ingredient(unit="kg"))
    elif case == "inactive_ingredient": rows[0][1]["is_active"] = False
    before = deepcopy(inputs)
    with pytest.raises(OrderCompletionError) as error:
        calculate_order_requirements(**inputs)
    assert error.value.code == code
    assert str(error.value) == code
    assert inputs == before


@pytest.mark.parametrize("value", [0, -1, True, "1", 1.0, None, 2147483648])
def test_context_identifiers_are_strict(inputs, value):
    inputs["restaurant_id"] = value
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


@pytest.mark.parametrize("value", [0, -1, True, "2", 2.0, None, 2147483648])
def test_line_quantities_are_strict(inputs, value):
    inputs["order_items"][0]["quantity"] = value
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


@pytest.mark.parametrize("target", ["order", "order_items", "menu_items", "recipe", "ingredient"])
def test_invalid_record_ids_cannot_compare_equal_as_booleans(inputs, target):
    if target == "order": row = inputs["order"]
    elif target in {"order_items", "menu_items"}: row = inputs[target][0]
    else: row = inputs["recipe_rows"][0][0 if target == "recipe" else 1]
    row["id"] = True
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


@pytest.mark.parametrize("value", [
    Decimal("0"), Decimal("-1"), Decimal("100000000"), Decimal("0.00001"),
    Decimal("NaN"), Decimal("Infinity"), 1.5, True, "150", None,
])
def test_recipe_values_are_exact_positive_saved_decimals(inputs, value):
    inputs["recipe_rows"][0][0]["quantity_required"] = value
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


@pytest.mark.parametrize("target", ["sale_price", "menu_price", "unit_cost"])
@pytest.mark.parametrize("value", [Decimal("-1"), Decimal("NaN"), 1.0, "1"])
def test_invalid_saved_prices_and_costs_are_not_silently_ignored(inputs, target, value):
    if target == "sale_price": inputs["order_items"][0]["sale_price"] = value
    elif target == "menu_price": inputs["menu_items"][0]["price"] = value
    else: inputs["recipe_rows"][0][1]["unit_cost"] = value
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


def test_missing_fields_and_naive_creation_time_reject(inputs):
    inputs["order"]["created_at"] = datetime(2026, 1, 15)
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)
    del inputs["order"]["created_at"]
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


def test_model_instance_cannot_bypass_loaded_mapping_boundary(inputs):
    invalid = OrderItemRead.model_construct(**{**line(), "quantity": True})
    inputs["order_items"][0] = invalid
    with pytest.raises(OrderCompletionError, match="invalid_completion_data"):
        calculate_order_requirements(**inputs)


def minimal(inputs, quantities, recipes):
    inputs["order_items"] = [line(i, i, q) for i, q in enumerate(quantities, 1)]
    inputs["menu_items"] = [menu(i) for i in range(1, len(quantities)+1)]
    inputs["recipe_rows"] = [
        (recipe(i, i, quantity=q), ingredient()) for i, q in enumerate(recipes, 1)
    ]
    return inputs


@pytest.mark.parametrize("precision", [2, 6, 28])
def test_fractional_calculation_ignores_and_preserves_ambient_context(inputs, precision):
    minimal(inputs, [3, 7], ["0.1250", "0.0001"])
    with localcontext() as ctx:
        ctx.prec = precision
        ctx.traps[Inexact] = True
        ctx.clear_flags()
        before = (ctx.prec, ctx.traps.copy(), ctx.flags.copy())
        result = calculate_order_requirements(**inputs)
        assert str(result[0].quantity_required) == "0.3757"
        assert (ctx.prec, ctx.traps, ctx.flags) == before


@pytest.mark.parametrize("quantities,recipes,expected", [
    ([1], ["0.0001"], "0.0001"),
    ([1], ["99999999.9999"], "99999999.9999"),
    ([2147483647], ["0.0001"], "214748.3647"),
])
def test_representable_boundaries(inputs, quantities, recipes, expected):
    result = calculate_order_requirements(**minimal(inputs, quantities, recipes))
    assert str(result[0].quantity_required) == expected


@pytest.mark.parametrize("quantities,recipes", [
    ([2], ["50000000"]),
    ([1, 1], ["99999999.9999", "0.0001"]),
    ([2147483647], ["99999999.9999"]),
])
def test_unrepresentable_aggregate_is_rejected_not_split(inputs, quantities, recipes):
    with pytest.raises(OrderCompletionError, match="requirement_out_of_range"):
        calculate_order_requirements(**minimal(inputs, quantities, recipes))


def test_no_preview_plan_limit_is_imported_into_order_calculation(inputs):
    result = calculate_order_requirements(**minimal(inputs, [1]*101, ["0.0001"]*101))
    assert str(result[0].quantity_required) == "0.0101"


def test_input_ordering_does_not_change_result(inputs):
    expected = calculate_order_requirements(**inputs)
    for key in ["order_items", "menu_items", "recipe_rows"]:
        inputs[key].reverse()
    assert calculate_order_requirements(**inputs) == expected


def test_inputs_preserved_and_database_calls_forbidden(inputs, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Pure calculator attempted database access")
    for method in ["execute", "flush", "commit", "add", "delete"]:
        monkeypatch.setattr(Session, method, forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    before = deepcopy(inputs)
    first = calculate_order_requirements(**inputs)
    assert first == calculate_order_requirements(**inputs)
    assert inputs == before
