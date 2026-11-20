"""Forecast-origin features for 1-7 day ahead takeaway forecasts (v3).

Each row stands on an origin day t (the day the forecast is made, after its
sales are recorded) and predicts target day t + h for horizon h in 1..7. Every
feature uses only quantities on or before t, so the same row can be built for a
real future week. Quantities use v2's active-day zero assumption; a target day
is assumed to be an opening day, and only targets that were active are scored.
"""

import pandas as pd

from ml.src.features.takeaway_v2 import active_series

FEATURE_VERSION = "takeaway-origin-28d-h7-v3"
HORIZONS = tuple(range(1, 8))
WINDOW_DAYS = 28
NUMERIC = [
    "horizon",
    "target_weekday",
    "target_month",
    "last_known",
    "same_weekday_1w",
    "same_weekday_2w",
    "same_weekday_4w",
    "mean_7",
    "mean_28",
]
CATEGORICAL = ["restaurant_key", "menu_item_key"]
FEATURES = [*CATEGORICAL, *NUMERIC]
BASELINE = "same_weekday_1w"
ROW_KEY = ["restaurant_key", "menu_item_key", "origin_date", "horizon"]


def build_horizon_panel(observed, items, first_origin, last_origin, horizons=HORIZONS):
    """One row per item, origin day in [first_origin, last_origin] and horizon.

    `date` is the target day. `eligible_history` requires all 28 days ending at
    the origin to be known; that window contains every lag used (targets minus
    7, 14 and 28 days all fall inside it when h <= 7). `label_observed` is false
    for targets outside the data or on days with no restaurant records.
    """
    first, last = pd.Timestamp(first_origin), pd.Timestamp(last_origin)
    if first > last:
        raise ValueError("First origin must precede last origin")
    if not horizons or min(horizons) < 1 or max(horizons) > 7:
        raise ValueError("Horizons must lie in 1..7 so every lag precedes the origin")
    day = pd.Timedelta(days=1)
    series = active_series(
        observed, items, first - (WINDOW_DAYS - 1) * day, last + max(horizons) * day
    )
    origins = pd.date_range(first, last)
    frames = []
    for (restaurant, item), q in series.items():
        complete = q.notna().astype("int64").rolling(WINDOW_DAYS).sum().eq(WINDOW_DAYS)
        at_origin = {
            "last_known": q.reindex(origins).to_numpy(),
            "mean_7": q.rolling(7, min_periods=7).mean().reindex(origins).to_numpy(),
            "mean_28": q.rolling(WINDOW_DAYS, min_periods=WINDOW_DAYS)
            .mean()
            .reindex(origins)
            .to_numpy(),
            "eligible_history": complete.reindex(origins).to_numpy(dtype=bool),
        }
        for h in horizons:
            target = origins + h * day
            frame = pd.DataFrame(
                {
                    "restaurant_key": restaurant,
                    "menu_item_key": item,
                    "origin_date": origins,
                    "date": target,
                    "horizon": h,
                    "target_weekday": target.dayofweek,
                    "target_month": target.month,
                    **at_origin,
                }
            )
            for weeks in (1, 2, 4):
                frame[f"same_weekday_{weeks}w"] = q.reindex(
                    target - 7 * weeks * day
                ).to_numpy()
            frame["quantity_observed"] = q.reindex(target).to_numpy()
            frame["label_observed"] = frame["quantity_observed"].notna()
            frames.append(frame)
    return pd.concat(frames, ignore_index=True)
