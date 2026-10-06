from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext
from itertools import product

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory
from app.schemas import InventoryRead
from app.schemas.inventory_low_stock import InventoryLowStockBalance, InventoryLowStockIngredient, InventoryLowStockThreshold
from app.services.inventory_low_stock import InventoryLowStockConsistencyError, calculate_inventory_low_stock


STAMP = datetime(2026, 1, 15, tzinfo=timezone.utc)


def ingredient(**changes):
    data = dict(id=1, restaurant_id=1, name="Rice", unit="grams", is_active=True)
    data.update(changes)
    return data


def balance(**changes):
    data = dict(id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=Decimal("9"), updated_at=STAMP)
    data.update(changes)
    return data


def threshold(**changes):
    data = dict(restaurant_id=1, ingredient_id=1, threshold_quantity=Decimal("10"), unit="grams")
    data.update(changes)
    return data


def calculate(ingredients=None, balances=None, thresholds=None, restaurant_id=1):
    return calculate_inventory_low_stock(restaurant_id,
        [ingredient()] if ingredients is None else ingredients,
        [balance()] if balances is None else balances,
        [threshold()] if thresholds is None else thresholds)


def assert_inconsistent(**arguments):
    with pytest.raises(InventoryLowStockConsistencyError) as caught:
        calculate(**arguments)
    assert caught.value.code == str(caught.value) == "low_stock_state_inconsistent"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


@pytest.mark.parametrize("stock,cutoff,expected", [
    ("9", "10", "low_stock"), ("10", "10", "low_stock"),
    ("10.0001", "10", "above_threshold"), ("0", "0", "low_stock"),
    ("0.0001", "0", "above_threshold"), ("99999999.9999", "99999999.9999", "low_stock"),
])
def test_exact_inclusive_comparison(stock, cutoff, expected):
    result = calculate(balances=[balance(quantity_on_hand=Decimal(stock))], thresholds=[threshold(threshold_quantity=Decimal(cutoff))])
    row = result.ingredients[0]
    assert row.status == expected
    assert row.quantity_on_hand == Decimal(stock)
    assert row.threshold_quantity == Decimal(cutoff)
    assert row.stock_updated_at == STAMP


@pytest.mark.parametrize("active,has_stock,has_policy", list(product([False, True], repeat=3)))
def test_all_presence_absence_combinations_keep_independent_facts(active, has_stock, has_policy):
    row = calculate(ingredients=[ingredient(is_active=active)], balances=[balance()] if has_stock else [], thresholds=[threshold()] if has_policy else []).ingredients[0]
    expected = "inactive" if not active else "unknown_stock" if not has_stock else "unconfigured" if not has_policy else "low_stock"
    assert row.status == expected
    assert (row.quantity_on_hand is not None) == (row.stock_updated_at is not None) == has_stock
    assert (row.threshold_quantity is not None) == (row.threshold_unit is not None) == has_policy


@pytest.mark.parametrize("restaurant_id", [0, -1, 2147483648, True, "1", 1.0, None])
def test_context_identifier_is_strict(restaurant_id):
    assert_inconsistent(restaurant_id=restaurant_id)


@pytest.mark.parametrize("unit", ["Grams", " grams", "grams ", "gráms", "GRAMS"])
@pytest.mark.parametrize("active,has_stock", list(product([False, True], repeat=2)))
def test_exact_unit_mismatch_fails_before_any_classification(unit, active, has_stock):
    assert_inconsistent(ingredients=[ingredient(is_active=active)], balances=[balance()] if has_stock else [], thresholds=[threshold(unit=unit)])


def test_unicode_whitespace_unit_is_preserved_without_normalization():
    row = calculate(ingredients=[ingredient(unit=" GrÁms ")], thresholds=[threshold(unit=" GrÁms ")]).ingredients[0]
    assert row.unit == row.threshold_unit == " GrÁms "


@pytest.mark.parametrize("unit", ["", " ", None, 5, "x" * 51])
def test_invalid_ingredient_unit_rejected_without_stock_or_threshold(unit):
    assert_inconsistent(ingredients=[ingredient(unit=unit, is_active=False)], balances=[], thresholds=[])


@pytest.mark.parametrize("arguments", [
    {"ingredients": [ingredient(), ingredient()]},
    {"ingredients": [ingredient(restaurant_id=2)]},
    {"balances": [balance(), balance(id=2)]},
    {"ingredients": [ingredient(), ingredient(id=2)], "balances": [balance(), balance(ingredient_id=2)]},
    {"balances": [balance(restaurant_id=2)]}, {"balances": [balance(ingredient_id=2)]},
    {"thresholds": [threshold(), threshold()]}, {"thresholds": [threshold(restaurant_id=2)]},
    {"thresholds": [threshold(ingredient_id=2)]},
    {"ingredients": [], "balances": [balance()], "thresholds": []},
    {"ingredients": [], "balances": [], "thresholds": [threshold()]},
    {"balances": [balance(quantity_on_hand=1.0)]},
    {"thresholds": [threshold(threshold_quantity=True)]},
    {"balances": [balance(updated_at=123)]},
    {"balances": [balance(updated_at=datetime(2026, 1, 15))]},
    {"ingredients": [ingredient(unexpected="snapshot-secret")]},
    {"balances": [balance(unexpected="snapshot-secret")]},
    {"thresholds": [threshold(unexpected="snapshot-secret")]},
])
def test_whole_calculation_rejects_inconsistent_supplied_rows(arguments):
    assert_inconsistent(**arguments)


@pytest.mark.parametrize("field", ["restaurant_id", "ingredient_id", "threshold_quantity", "unit"])
def test_partial_policy_fails(field):
    data = threshold()
    del data[field]
    assert_inconsistent(thresholds=[data])


@pytest.mark.parametrize("model,data,parameter,changes", [
    (InventoryLowStockIngredient, ingredient(), "ingredients", {"is_active": 1}),
    (InventoryLowStockBalance, balance(), "balances", {"quantity_on_hand": "9"}),
    (InventoryLowStockThreshold, threshold(), "thresholds", {"unit": "Grams"}),
    (InventoryRead, balance(), "balances", {"updated_at": 123}),
])
@pytest.mark.parametrize("bypass", ["construct", "copy"])
def test_bypassed_dtos_are_revalidated(model, data, parameter, changes, bypass):
    invalid = model.model_construct(**(data | changes)) if bypass == "construct" else model(**data).model_copy(update=changes)
    assert_inconsistent(**{parameter: [invalid]})


def test_known_inventory_read_uses_raw_decimal_fields_not_serializer(monkeypatch):
    loaded = InventoryRead(**balance())
    def forbidden(*args, **kwargs):
        raise AssertionError("DTO serializer must not be called")
    monkeypatch.setattr(InventoryRead, "model_dump", forbidden)
    assert calculate(balances=[loaded]).ingredients[0].status == "low_stock"


def test_known_valid_projection_dtos_are_accepted():
    assert calculate(ingredients=[InventoryLowStockIngredient(**ingredient())],
                     balances=[InventoryLowStockBalance(**balance())],
                     thresholds=[InventoryLowStockThreshold(**threshold())]).ingredients[0].status == "low_stock"


def test_repeated_calls_do_not_mutate_inputs_and_sort_one_shot_iterables():
    ingredients = [ingredient(id=2), ingredient()]
    balances = [balance(id=2, ingredient_id=2), balance()]
    thresholds = [threshold(ingredient_id=2), threshold()]
    before = deepcopy((ingredients, balances, thresholds))
    result = calculate(ingredients=iter(ingredients), balances=iter(balances), thresholds=iter(thresholds))
    assert [row.ingredient_id for row in result.ingredients] == [1, 2]
    assert result == calculate(ingredients=ingredients, balances=balances, thresholds=thresholds)
    assert (ingredients, balances, thresholds) == before
    assert calculate(ingredients=[], balances=[], thresholds=[]).ingredients == ()


def test_forbidden_database_and_lazy_orm_access(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No database or lazy attribute access is permitted")
    for owner, methods in [(Engine, ["connect", "begin"]), (Session, ["execute", "query", "get", "flush", "commit", "add", "delete", "connection"])]:
        for method in methods:
            monkeypatch.setattr(owner, method, forbidden)
    assert calculate().ingredients[0].status == "low_stock"
    for row, parameter in [(Ingredient(**ingredient()), "ingredients"), (Inventory(**balance()), "balances")]:
        assert_inconsistent(**{parameter: [row]})
    class Lazy:
        @property
        def id(self):
            forbidden()
    assert_inconsistent(ingredients=[Lazy()])


def test_restrictive_decimal_context_preserved_during_exact_comparison():
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        context.clear_flags()
        before = (context.prec, context.flags.copy(), context.traps.copy())
        result = calculate(balances=[balance(quantity_on_hand=Decimal("99999999.999900"))], thresholds=[threshold(threshold_quantity=Decimal("99999999.9999"))])
        assert result.ingredients[0].status == "low_stock"
        assert result.model_dump(mode="json")["ingredients"][0]["quantity_on_hand"] == "99999999.9999"
        assert (context.prec, context.flags, context.traps) == before


@pytest.mark.parametrize("model,data,parameter", [
    (InventoryLowStockIngredient, ingredient(), "ingredients"),
    (InventoryLowStockBalance, balance(), "balances"),
    (InventoryLowStockThreshold, threshold(), "thresholds"),
    (InventoryRead, balance(), "balances"),
])
def test_copied_dto_unknown_fields_are_not_silently_dropped(model, data, parameter):
    assert_inconsistent(**{parameter: [model(**data).model_copy(update={"unexpected": "snapshot-secret"})]})


@pytest.mark.parametrize("value", [Decimal("-1"), Decimal("0.00001"), Decimal("100000000"),
    Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), 1.0, True, "1"])
@pytest.mark.parametrize("parameter,field,make_row", [
    ("balances", "quantity_on_hand", balance),
    ("thresholds", "threshold_quantity", threshold),
])
def test_invalid_saved_quantities_fail_before_inactive_classification(value, parameter, field, make_row):
    assert_inconsistent(ingredients=[ingredient(is_active=False)], **{parameter: [make_row(**{field: value})]})
