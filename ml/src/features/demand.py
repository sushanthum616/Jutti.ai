"""Build calendar and strictly historical sales features for next-day forecasts."""

from datetime import date, timedelta

import pandas as pd

from ml.src.training.seasonal_naive import previous_week_predictions

LOOKBACK_DAYS = 28
CATEGORICAL_FEATURES = ["restaurant_id", "menu_item_id", "weekday"]
NUMERIC_FEATURES = [
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "mean_previous_7",
    "mean_previous_28",
    "mean_previous_4_same_weekdays",
]
FEATURE_COLUMNS = CATEGORICAL_FEATURES + NUMERIC_FEATURES
FEATURE_VERSION = "daily-history-v1"


def build_features(sales: pd.DataFrame) -> pd.DataFrame:
    """Preserve all rows, leaving insufficient-history features empty.

    The input validator requires consecutive dates within each series, so grouped
    shifts represent calendar lags. Every rolling window ends at t-1 or earlier.
    Current-day quantity remains a label and is never included in FEATURE_COLUMNS.
    """
    frame = previous_week_predictions(sales).drop(
        columns=["predicted_quantity", "source_date"]
    )
    return _add_history_features(frame)


def _add_history_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Shared formulas for validated training history and an unlabeled target row."""
    frame = (
        frame.sort_values(["date", "restaurant_id", "menu_item_id"])
        .reset_index(drop=True)
        .copy()
    )
    groups = frame.groupby(["restaurant_id", "menu_item_id"])["quantity_sold"]
    frame["weekday"] = frame["date"].dt.dayofweek
    for lag in (1, 7, 14, 28):
        frame[f"lag_{lag}"] = groups.shift(lag)
    for window in (7, 28):
        frame[f"mean_previous_{window}"] = groups.transform(
            lambda values, window=window: (
                values.shift(1).rolling(window, min_periods=window).mean()
            )
        )
    same_weekdays = pd.concat([groups.shift(lag) for lag in (7, 14, 21, 28)], axis=1)
    frame["mean_previous_4_same_weekdays"] = same_weekdays.mean(axis=1, skipna=False)
    return frame


def build_next_day_features(
    history: pd.DataFrame, target_date: date, restaurant_id: int, menu_item_id: int
) -> pd.DataFrame:
    """Build one feature row, requiring 28 consecutive days ending at target-1.

    Training and inference share the exact same lag/rolling formulas. The target
    has an explicitly missing label, not a fabricated sale, and is never persisted.
    """
    frame = previous_week_predictions(history).drop(
        columns=["predicted_quantity", "source_date"]
    )
    series = frame.loc[
        (frame["restaurant_id"] == restaurant_id)
        & (frame["menu_item_id"] == menu_item_id)
    ]
    if series.empty:
        raise ValueError("No history for the requested restaurant/menu item.")
    if series["date"].max().date() != target_date - timedelta(days=1):
        raise ValueError(
            "Only next-day forecasts are supported: history must end exactly one day before the target."
        )
    if len(series) < LOOKBACK_DAYS:
        raise ValueError(
            f"At least {LOOKBACK_DAYS} consecutive history days are required."
        )
    series = series.tail(LOOKBACK_DAYS)
    target = pd.DataFrame(
        [
            {
                "restaurant_id": restaurant_id,
                "menu_item_id": menu_item_id,
                "date": pd.Timestamp(target_date),
                "quantity_sold": pd.NA,
                "is_synthetic": bool(series["is_synthetic"].iloc[0]),
            }
        ]
    )
    combined = pd.concat([series, target], ignore_index=True)
    combined["quantity_sold"] = combined["quantity_sold"].astype("Int64")
    result = _add_history_features(combined).tail(1)[FEATURE_COLUMNS]
    if result.isna().any().any():
        raise ValueError("Missing historical features; forecast cannot be computed.")
    return result
