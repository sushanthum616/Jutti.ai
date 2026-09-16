"""Previous-week baseline for rolling, one-day-ahead menu-item forecasts."""

import pandas as pd

from ml.src.data.daily_sales import COLUMNS, KEY, validate_daily_sales

MODEL_VERSION = "seasonal-naive-7d-v1"
LAG_DAYS = 7


def previous_week_predictions(sales: pd.DataFrame) -> pd.DataFrame:
    """Attach exact t-7 sales for the same restaurant/item; leave warm-up rows empty.

    Predictions use only the observation seven calendar days before the target,
    even when the supplied table also contains future observations for scoring.
    This is an offline backtest helper, not a production forecast service.
    """
    validation = validate_daily_sales(sales)
    if not validation["valid"]:
        raise ValueError("Invalid sales data: " + "; ".join(validation["errors"]))
    frame = sales.loc[:, COLUMNS].copy()
    for column in ("restaurant_id", "menu_item_id", "quantity_sold"):
        frame[column] = frame[column].astype("int64")
    frame["date"] = pd.to_datetime(frame["date"], format="%Y-%m-%d")
    frame["is_synthetic"] = frame["is_synthetic"].astype("string").str.lower() == "true"
    prior = frame[KEY + ["quantity_sold"]].rename(
        columns={"quantity_sold": "predicted_quantity"}
    )
    prior["predicted_quantity"] = prior["predicted_quantity"].astype("Int64")
    prior["source_date"] = prior["date"]
    prior["date"] = prior["date"] + pd.Timedelta(days=LAG_DAYS)
    result = frame.merge(prior, on=KEY, how="left", validate="one_to_one")
    result["predicted_quantity"] = result["predicted_quantity"].astype("Int64")
    return result.sort_values(["date", "restaurant_id", "menu_item_id"]).reset_index(
        drop=True
    )
