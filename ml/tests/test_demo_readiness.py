"""Readiness arithmetic: window, run-out day, status, orders and costs."""

import pandas as pd
import pytest

from ml.src.data.recipe_table import DEFAULT_TABLE, load_recipe_table
from ml.src.demo_readiness import (
    DEFAULT_STOCK,
    load_prices,
    load_stock,
    readiness,
    summarize,
)


def needs(rows):
    frame = pd.DataFrame(
        rows, columns=["restaurant_key", "date", "ingredient_key", "required_amount"]
    )
    return frame.assign(unit="g", name=frame.ingredient_key, category="test")


def stock(rows):
    return pd.DataFrame(
        rows, columns=["restaurant_key", "ingredient_key", "quantity_on_hand"]
    ).assign(unit="g", as_of_display_date="2026-11-14")


PRICES = pd.DataFrame(
    {"ingredient_key": ["chicken"], "price_gbp_per_kg": [6.0], "basis": ["direct"]}
)


def test_shortage_run_out_day_order_and_cost():
    data = needs(
        [
            ("r1", "2026-11-14", "chicken", 9999),  # snapshot day: already in stock
            ("r1", "2026-11-15", "chicken", 400),
            ("r1", "2026-11-16", "chicken", 400),
            ("r1", "2026-11-22", "chicken", 9999),  # after the target day
            ("r1", "2026-11-15", "mint", 10),
        ]
    )
    rows = readiness(
        data, stock([("r1", "chicken", 500), ("r1", "mint", 100)]), PRICES, "2026-11-16"
    ).set_index("ingredient_key")
    chicken = rows.loc["chicken"]
    assert chicken.needed_through_target == 800
    assert chicken.needed_on_target == 400
    assert chicken.shortfall == 300
    assert chicken.runs_out_on == "2026-11-16"
    assert chicken.status == "short"
    assert chicken.suggested_order == 500
    assert chicken.suggested_order_cost_gbp == 3.0
    assert rows.loc["mint", "status"] == "ok"
    assert pd.isna(rows.loc["mint", "suggested_order_cost_gbp"])


def test_tight_when_less_than_twenty_percent_remains():
    data = needs([("r1", "2026-11-15", "chicken", 1000)])
    rows = readiness(data, stock([("r1", "chicken", 1100)]), PRICES, "2026-11-15")
    assert rows.status.tolist() == ["tight"]
    assert rows.suggested_order.tolist() == [0]


def test_missing_stock_row_is_an_error_not_zero():
    data = needs([("r1", "2026-11-15", "chicken", 100)])
    with pytest.raises(ValueError, match="No stock balance"):
        readiness(data, stock([("r1", "mint", 100)]), PRICES, "2026-11-15")


def test_summary_marks_restaurant_not_ready_and_lists_unpriced_orders():
    data = needs(
        [("r1", "2026-11-15", "chicken", 1000), ("r1", "2026-11-15", "mint", 50)]
    )
    rows = readiness(
        data, stock([("r1", "chicken", 2000), ("r1", "mint", 10)]), PRICES, "2026-11-15"
    )
    (summary,) = summarize(rows)
    assert summary["ready"] is False
    assert summary["short"] == ["mint"]
    assert summary["unpriced_items_to_order"] == ["mint"]
    assert summary["forecast_use_cost_gbp_priced"] == 6.0


def test_committed_prices_and_stock_are_valid():
    table = load_recipe_table()
    prices = load_prices(DEFAULT_TABLE, table)
    snapshot = load_stock(DEFAULT_STOCK, table)
    assert len(prices) == 13
    assert set(prices.basis) == {"direct", "proxy"}
    assert snapshot.groupby("restaurant_key").size().to_dict() == {
        "takeaway_r1": 27,
        "takeaway_r2": 26,
    }
