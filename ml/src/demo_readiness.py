"""'Are we prepared for Saturday?' readiness report for the demo.

Combines the v3 forward forecast, the illustrative recipe table, a demo stock
snapshot and ONS 2019 retail prices. For each restaurant and ingredient it shows
forecast use from the day after the snapshot through the target day, assuming no
deliveries in between, and flags shortages with a suggested order. A missing
stock row is an error, never zero stock. Nothing here places an order.
"""

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from ml.src.data.recipe_table import (
    DEFAULT_FORECAST,
    DEFAULT_TABLE,
    REPO,
    ingredient_requirements,
    load_recipe_table,
)

DEFAULT_STOCK = REPO / "data/demo/stock-snapshot-v1/stock_on_hand.csv"
TIGHT_BUFFER = 0.2  # less than 20% left over after the target day counts as tight
ORDER_STEP_G = 500
NOTICE = (
    "Demo readiness check. Forecast: takeaway-horizon-rf-v3 (research model, replayed "
    "2019 history with shifted dates). Recipes and stock are illustrative demo data. "
    "Prices are 2019 UK average retail prices (ONS) in GBP, for priced ingredients "
    "only. Covers the 39 forecast menu items, not the whole menu. Assumes no "
    "deliveries before the target day."
)


def load_prices(folder=DEFAULT_TABLE, table=None):
    prices = pd.read_csv(Path(folder) / "ingredient_prices.csv")
    if prices.ingredient_key.duplicated().any():
        raise ValueError("ingredient_prices: duplicate ingredients")
    if not (pd.to_numeric(prices.price_gbp_per_kg, errors="raise") > 0).all():
        raise ValueError("ingredient_prices: prices must be positive")
    if table is not None:
        unknown = set(prices.ingredient_key) - set(table["ingredients"].ingredient_key)
        if unknown:
            raise ValueError(
                f"ingredient_prices: unknown ingredients {sorted(unknown)}"
            )
    return prices


def load_stock(path=DEFAULT_STOCK, table=None):
    stock = pd.read_csv(path)
    keys = ["restaurant_key", "ingredient_key"]
    if stock[keys].isna().any().any() or stock.duplicated(keys).any():
        raise ValueError("stock: missing or duplicate restaurant/ingredient rows")
    if not (pd.to_numeric(stock.quantity_on_hand, errors="raise") >= 0).all():
        raise ValueError("stock: quantities must be nonnegative")
    if stock.as_of_display_date.nunique() != 1:
        raise ValueError("stock: expected a single snapshot date")
    if table is not None:
        units = stock.merge(table["ingredients"], on="ingredient_key", how="left")
        if units.unit_y.isna().any():
            raise ValueError("stock: unknown ingredients")
        if not units.unit_x.eq(units.unit_y).all():
            raise ValueError("stock: unit differs from the ingredient's unit")
    return stock


def readiness(needs, stock, prices, target_day):
    """One row per restaurant and ingredient used between the snapshot and target."""
    as_of = stock.as_of_display_date.iloc[0]
    window = needs.loc[(needs.date > as_of) & (needs.date <= target_day)].copy()
    if window.empty:
        raise ValueError(f"No forecast days after {as_of} up to {target_day}")
    window = window.sort_values("date")
    window["cumulative"] = window.groupby(
        ["restaurant_key", "ingredient_key"]
    ).required_amount.cumsum()
    keys = ["restaurant_key", "ingredient_key"]
    rows = window.groupby(keys + ["name", "category", "unit"], as_index=False).agg(
        needed_through_target=("required_amount", "sum")
    )
    on_target = window.loc[window.date == target_day, keys + ["required_amount"]]
    rows = rows.merge(
        on_target.rename(columns={"required_amount": "needed_on_target"}),
        on=keys,
        how="left",
    ).fillna({"needed_on_target": 0.0})
    rows = rows.merge(
        stock[keys + ["quantity_on_hand"]], on=keys, how="left", validate="one_to_one"
    )
    if rows.quantity_on_hand.isna().any():
        missing = rows.loc[rows.quantity_on_hand.isna(), keys].to_dict("records")
        raise ValueError(f"No stock balance for needed ingredients: {missing}")
    merged = window.merge(stock[keys + ["quantity_on_hand"]], on=keys)
    runs_out = (
        merged.loc[merged.cumulative > merged.quantity_on_hand]
        .groupby(keys)
        .date.min()
        .rename("runs_out_on")
        .reset_index()
    )
    rows = rows.merge(runs_out, on=keys, how="left")
    rows["remaining_after_target"] = rows.quantity_on_hand - rows.needed_through_target
    rows["shortfall"] = (-rows.remaining_after_target).clip(lower=0)
    rows["status"] = "ok"
    tight = rows.remaining_after_target < TIGHT_BUFFER * rows.needed_through_target
    rows.loc[tight, "status"] = "tight"
    rows.loc[rows.shortfall > 0, "status"] = "short"
    rows["suggested_order"] = [
        math.ceil(s / ORDER_STEP_G) * ORDER_STEP_G if s > 0 else 0
        for s in rows.shortfall
    ]
    rows = rows.merge(
        prices[["ingredient_key", "price_gbp_per_kg", "basis"]].rename(
            columns={"basis": "price_basis"}
        ),
        on="ingredient_key",
        how="left",
    )
    rows["suggested_order_cost_gbp"] = (
        rows.suggested_order / 1000 * rows.price_gbp_per_kg
    ).round(2)
    rows["forecast_use_cost_gbp"] = (
        rows.needed_through_target / 1000 * rows.price_gbp_per_kg
    ).round(2)
    for column in (
        "needed_through_target",
        "needed_on_target",
        "remaining_after_target",
        "shortfall",
    ):
        rows[column] = rows[column].round(1)
    order = {"short": 0, "tight": 1, "ok": 2}
    rows = rows.sort_values(
        ["restaurant_key", "status", "shortfall", "ingredient_key"],
        key=lambda c: c.map(order) if c.name == "status" else c,
        ascending=[True, True, False, True],
    ).reset_index(drop=True)
    rows.insert(2, "as_of", as_of)
    rows.insert(3, "target_day", target_day)
    return rows


def summarize(rows):
    result = []
    for restaurant, group in rows.groupby("restaurant_key", sort=True):
        priced = group.price_gbp_per_kg.notna()
        weight = group.needed_through_target.sum()
        result.append(
            {
                "restaurant_key": restaurant,
                "ready": bool((group.status != "short").all()),
                "short": group.loc[group.status == "short", "name"].tolist(),
                "tight": group.loc[group.status == "tight", "name"].tolist(),
                "ingredients_checked": len(group),
                "suggested_order_cost_gbp_priced": round(
                    float(group.suggested_order_cost_gbp.sum()), 2
                ),
                "unpriced_items_to_order": group.loc[
                    (group.suggested_order > 0) & ~priced, "name"
                ].tolist(),
                "forecast_use_cost_gbp_priced": round(
                    float(group.forecast_use_cost_gbp.sum()), 2
                ),
                "priced_share_of_needed_weight_percent": round(
                    float(
                        100 * group.loc[priced, "needed_through_target"].sum() / weight
                    ),
                    1,
                )
                if weight
                else None,
            }
        )
    return result


def render_markdown(rows, summary):
    first = rows.iloc[0]
    text = [
        f"# Are we prepared for {first.target_day}?",
        "",
        f"> {NOTICE}",
        "",
        (
            f"Stock as of close on {first.as_of}; forecast use from the next day through "
            f"{first.target_day}."
        ),
    ]
    for s in summary:
        group = rows.loc[rows.restaurant_key == s["restaurant_key"]]
        verdict = (
            "**Ready**"
            if s["ready"]
            else f"**Not ready: {len(s['short'])} ingredient(s) short**"
        )
        text += ["", f"## {s['restaurant_key']}: {verdict}", ""]
        flagged = group.loc[group.status != "ok"]
        if not flagged.empty:
            text += [
                (
                    "| Ingredient | Status | On hand (kg) | Needed through target (kg) "
                    "| Runs out on | Suggested order (kg) | Order cost (GBP) |"
                ),
                "| --- | --- | ---: | ---: | --- | ---: | ---: |",
            ]
            for r in flagged.itertuples():
                cost = (
                    "not priced"
                    if pd.isna(r.suggested_order_cost_gbp)
                    else f"{r.suggested_order_cost_gbp:.2f}"
                )
                runs_out = "" if pd.isna(r.runs_out_on) else r.runs_out_on
                text.append(
                    f"| {r.name} | {r.status} | {r.quantity_on_hand / 1000:.1f} | "
                    f"{r.needed_through_target / 1000:.2f} | {runs_out} | "
                    f"{r.suggested_order / 1000:.1f} | {cost} |"
                )
        text += [
            "",
            f"{len(group) - len(flagged)} other ingredients are covered with at least "
            f"{TIGHT_BUFFER:.0%} to spare. Suggested order cost for priced items: "
            f"GBP {s['suggested_order_cost_gbp_priced']:.2f}"
            + (
                f" (not priced: {', '.join(s['unpriced_items_to_order'])})."
                if s["unpriced_items_to_order"]
                else "."
            ),
            (
                f"Forecast ingredient use through the target day costs about GBP "
                f"{s['forecast_use_cost_gbp_priced']:.2f} for priced ingredients, which are "
                f"{s['priced_share_of_needed_weight_percent']}% of the needed weight."
            ),
        ]
    return "\n".join(text) + "\n"


def build(output, table_dir, stock_path, forecast_path, target_day=None):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Choose a new output directory")
    table = load_recipe_table(table_dir)
    prices = load_prices(table_dir, table)
    stock = load_stock(stock_path, table)
    forecast = pd.read_csv(forecast_path)
    if "display_date" not in forecast:
        raise ValueError("The forecast needs display dates to match the stock snapshot")
    if target_day is None:
        target_day = forecast.loc[
            forecast.target_weekday == "Saturday", "display_date"
        ].iloc[0]
    rows = readiness(
        ingredient_requirements(forecast, table), stock, prices, target_day
    )
    summary = summarize(rows)
    output.mkdir(parents=True)
    rows.to_csv(output / "readiness.csv", index=False)
    (output / "readiness.json").write_text(
        json.dumps(
            {
                "report_kind": "demo_readiness",
                "notice": NOTICE,
                "as_of": rows.as_of.iloc[0],
                "target_day": target_day,
                "restaurants": summary,
            },
            indent=2,
        )
        + "\n"
    )
    (output / "README.md").write_text(render_markdown(rows, summary))
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    parser.add_argument("--stock", type=Path, default=DEFAULT_STOCK)
    parser.add_argument("--forecast", type=Path, default=DEFAULT_FORECAST)
    parser.add_argument("--target-day")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    _, summary = build(
        args.output_dir, args.table, args.stock, args.forecast, args.target_day
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
