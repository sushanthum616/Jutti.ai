"""Load the illustrative demo recipe table and turn dish forecasts into ingredient needs.

The table (data/demo/recipe-table-v1) is authored demo data: per-portion grams set
by the team, with ingredient lists checked against reference recipes where the
public dataset had one. It is not a real restaurant's recipe book.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[3]
DEFAULT_TABLE = REPO / "data/demo/recipe-table-v1"
DEFAULT_FORECAST = REPO / "ml/reports/takeaway-experiment-v3/forward_forecast.csv"
UNITS = {"g"}


def _unique(frame, columns, name):
    if frame[columns].isna().any().any():
        raise ValueError(f"{name}: missing values in {columns}")
    if frame.duplicated(columns).any():
        raise ValueError(f"{name}: duplicate rows for {columns}")


def load_recipe_table(folder=DEFAULT_TABLE):
    """Read and validate all four files; every reference must resolve."""
    folder = Path(folder)
    ingredients = pd.read_csv(folder / "ingredients.csv")
    dishes = pd.read_csv(folder / "dishes.csv", dtype={"reference_srno": "Int64"})
    recipes = pd.read_csv(folder / "recipes.csv")
    mapping = pd.read_csv(folder / "menu_item_mapping.csv")
    _unique(ingredients, ["ingredient_key"], "ingredients")
    _unique(dishes, ["dish_key"], "dishes")
    _unique(recipes, ["dish_key", "ingredient_key"], "recipes")
    _unique(mapping, ["restaurant_key", "menu_item_key"], "menu_item_mapping")
    if not set(ingredients.unit) <= UNITS or not set(recipes.unit) <= UNITS:
        raise ValueError(f"Only these units are supported: {sorted(UNITS)}")
    units = recipes.merge(
        ingredients[["ingredient_key", "unit"]], on="ingredient_key", how="left"
    )
    if units.unit_y.isna().any():
        missing = sorted(units.loc[units.unit_y.isna(), "ingredient_key"].unique())
        raise ValueError(f"recipes: unknown ingredients {missing}")
    if not units.unit_x.eq(units.unit_y).all():
        raise ValueError("recipes: unit differs from the ingredient's unit")
    quantity = pd.to_numeric(recipes.quantity_per_portion, errors="raise")
    if not (quantity > 0).all():
        raise ValueError("recipes: quantities must be positive")
    unknown = set(recipes.dish_key) - set(dishes.dish_key)
    if unknown:
        raise ValueError(f"recipes: unknown dishes {sorted(unknown)}")
    empty = set(dishes.dish_key) - set(recipes.dish_key)
    if empty:
        raise ValueError(f"dishes without any ingredient: {sorted(empty)}")
    unmapped = set(mapping.dish_key) - set(dishes.dish_key)
    if unmapped:
        raise ValueError(f"menu_item_mapping: unknown dishes {sorted(unmapped)}")
    unused = set(ingredients.ingredient_key) - set(recipes.ingredient_key)
    if unused:
        raise ValueError(f"ingredients never used: {sorted(unused)}")
    return {
        "ingredients": ingredients,
        "dishes": dishes,
        "recipes": recipes.assign(quantity_per_portion=quantity),
        "mapping": mapping,
    }


def ingredient_requirements(forecast, table, value="model_prediction"):
    """Expected ingredient amounts: forecast portions x grams per portion.

    `forecast` needs restaurant_key, menu_item_key, a date column and `value`.
    Every forecast item must be mapped to a dish, or this raises.
    """
    date = "display_date" if "display_date" in forecast else "date"
    keys = ["restaurant_key", "menu_item_key"]
    rows = forecast[keys + [date, value]].merge(
        table["mapping"][keys + ["dish_key"]],
        on=keys,
        how="left",
        validate="many_to_one",
    )
    if rows.dish_key.isna().any():
        missing = sorted(rows.loc[rows.dish_key.isna(), "menu_item_key"].unique())
        raise ValueError(f"Forecast items without a recipe mapping: {missing}")
    if (rows[value] < 0).any():
        raise ValueError("Forecast portions must be nonnegative")
    lines = rows.merge(table["recipes"], on="dish_key", validate="many_to_many")
    lines["required"] = lines[value] * lines.quantity_per_portion
    needs = lines.groupby(
        ["restaurant_key", date, "ingredient_key", "unit"], as_index=False
    ).required.sum()
    needs = needs.merge(
        table["ingredients"][["ingredient_key", "name", "category"]],
        on="ingredient_key",
        validate="many_to_one",
    )
    needs["required"] = needs.required.round(1)
    return needs.rename(columns={date: "date", "required": "required_amount"})


def render_markdown(needs, day, forecast, date_column="display_date"):
    """Readable summary for one target date, grouped by restaurant."""
    text = [
        f"# Ingredient needs for {day} (illustrative)",
        "",
        (
            "> Forecast portions from `takeaway-horizon-rf-v3` multiplied by the "
            "illustrative demo recipe table (data/demo/recipe-table-v1). Covers only the "
            "39 forecast menu items, not the full menu. Dates are replayed history."
        ),
    ]
    for restaurant, group in needs.loc[needs.date == day].groupby("restaurant_key"):
        portions = forecast.loc[
            (forecast.restaurant_key == restaurant) & (forecast[date_column] == day)
        ].model_prediction.sum()
        text += [
            "",
            f"## {restaurant}: about {portions:.0f} forecast portions",
            "",
            "| Ingredient | Category | Needed (kg) |",
            "| --- | --- | ---: |",
            *[
                f"| {r.name} | {r.category} | {r.required_amount / 1000:.2f} |"
                for r in group.sort_values(
                    "required_amount", ascending=False
                ).itertuples()
            ],
        ]
    return "\n".join(text) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    parser.add_argument("--forecast", type=Path, default=DEFAULT_FORECAST)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--day", help="Target date for the summary (default: Saturday)")
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError("Choose a new output directory")
    table = load_recipe_table(args.table)
    forecast = pd.read_csv(args.forecast)
    date = "display_date" if "display_date" in forecast else "date"
    needs = ingredient_requirements(forecast, table)
    day = args.day or forecast.loc[forecast.target_weekday == "Saturday", date].iloc[0]
    args.output_dir.mkdir(parents=True)
    needs.to_csv(args.output_dir / "ingredient_requirements.csv", index=False)
    (args.output_dir / "README.md").write_text(
        render_markdown(needs, day, forecast, date)
    )
    print(
        json.dumps(
            {
                "output": str(args.output_dir),
                "day": day,
                "dishes": int(table["dishes"].shape[0]),
                "ingredients": int(table["ingredients"].shape[0]),
                "rows": len(needs),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
