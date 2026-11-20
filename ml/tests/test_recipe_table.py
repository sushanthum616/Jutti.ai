"""Validation of the demo recipe table and the forecast-to-ingredient arithmetic."""

import shutil

import pandas as pd
import pytest

from ml.src.data.recipe_table import (
    DEFAULT_TABLE,
    ingredient_requirements,
    load_recipe_table,
)


def test_committed_table_is_valid_and_complete():
    table = load_recipe_table()
    assert len(table["dishes"]) == 21
    assert len(table["mapping"]) == 39
    assert table["mapping"].groupby("restaurant_key").size().to_dict() == {
        "takeaway_r1": 19,
        "takeaway_r2": 20,
    }


def test_requirements_multiply_portions_by_grams_and_sum_per_day():
    table = load_recipe_table()
    naan = table["mapping"].loc[table["mapping"].dish_key == "plain_naan"].iloc[0]
    rice = (
        table["mapping"]
        .loc[
            (table["mapping"].dish_key == "plain_rice")
            & (table["mapping"].restaurant_key == naan.restaurant_key)
        ]
        .iloc[0]
    )
    forecast = pd.DataFrame(
        {
            "restaurant_key": naan.restaurant_key,
            "menu_item_key": [naan.menu_item_key, rice.menu_item_key],
            "display_date": "2026-11-21",
            "model_prediction": [2.5, 4.0],
        }
    )
    needs = ingredient_requirements(forecast, table).set_index("ingredient_key")
    assert needs.loc["plain_flour", "required_amount"] == 2.5 * 120
    assert needs.loc["basmati_rice", "required_amount"] == 4.0 * 100
    assert needs.loc["butter", "required_amount"] == 2.5 * 10
    assert set(needs.date) == {"2026-11-21"}


def test_unmapped_forecast_item_is_rejected():
    forecast = pd.DataFrame(
        {
            "restaurant_key": ["takeaway_r1"],
            "menu_item_key": ["takeaway_r1:item:not-in-table"],
            "date": ["2019-08-10"],
            "model_prediction": [1.0],
        }
    )
    with pytest.raises(ValueError, match="without a recipe mapping"):
        ingredient_requirements(forecast, load_recipe_table())


@pytest.mark.parametrize(
    "fault, message",
    [
        ("unknown_ingredient", "unknown ingredients"),
        ("zero_quantity", "positive"),
        ("duplicate", "duplicate"),
        ("wrong_unit", "units"),
    ],
)
def test_broken_tables_are_rejected(tmp_path, fault, message):
    folder = tmp_path / "table"
    shutil.copytree(DEFAULT_TABLE, folder)
    recipes = pd.read_csv(folder / "recipes.csv")
    if fault == "unknown_ingredient":
        recipes.loc[0, "ingredient_key"] = "unicorn"
    elif fault == "zero_quantity":
        recipes.loc[0, "quantity_per_portion"] = 0
    elif fault == "duplicate":
        recipes = pd.concat([recipes, recipes.iloc[:1]])
    else:
        recipes.loc[0, "unit"] = "cup"
    recipes.to_csv(folder / "recipes.csv", index=False)
    with pytest.raises(ValueError, match=message):
        load_recipe_table(folder)
