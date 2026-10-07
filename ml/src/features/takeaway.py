"""Calendar-day features for a separate observed-order experiment."""

import numpy as np
import pandas as pd

KEY = ["restaurant_key", "menu_item_key", "date"]
FEATURE_VERSION = "takeaway-observed-28d-v1"
NUMERIC = [
    "weekday",
    "month",
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "mean_7",
    "mean_28",
]
FEATURES = ["menu_item_key", *NUMERIC]
SPLITS = {
    "train": ("2017-01-01", "2018-12-31"),
    "validation": ("2019-01-01", "2019-03-31"),
    "test": ("2019-04-01", "2019-07-31"),
}


def validate_observed(frame):
    """Reject ambiguous series, dates and targets rather than silently repairing."""
    if not set(KEY + ["quantity_observed"]).issubset(frame):
        raise ValueError("Missing observed-order columns")
    out = frame.copy()
    if out.empty or out[KEY].isna().any().any():
        raise ValueError("History and keys must be nonempty")
    for col in KEY[:2]:
        if not out[col].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError("Source keys must be nonempty strings")
    out["date"] = pd.to_datetime(out["date"], errors="raise")
    if (
        out["date"].dt.tz is not None
        or not out["date"].eq(out["date"].dt.normalize()).all()
    ):
        raise ValueError("Use timezone-naive calendar dates")
    if out.duplicated(KEY).any() or out["date"].isna().any():
        raise ValueError("Duplicate or invalid item/date keys")
    q = pd.to_numeric(out["quantity_observed"], errors="raise")
    if not np.isfinite(q).all() or (q <= 0).any() or (q % 1 != 0).any():
        raise ValueError(
            "This source contract contains positive observed integer quantities"
        )
    out["quantity_observed"] = q.astype("int64")
    return out.sort_values(KEY).reset_index(drop=True)


def build_panel(observed, start, end):
    """Reindex to calendar days without filling unknown labels or lag values.

    Eligibility requires every one of the previous 28 calendar days to have a
    recorded quantity. It does not depend on the target-day label.
    """
    observed = validate_observed(observed)
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if start > end:
        raise ValueError("Start must precede end")
    frames = []
    for (restaurant, item), group in observed.groupby(KEY[:2], sort=True):
        index = pd.date_range(start - pd.Timedelta(days=28), end)
        q = group.set_index("date")["quantity_observed"].reindex(index)
        frame = pd.DataFrame({"date": index, "quantity_observed": q.to_numpy()})
        frame["restaurant_key"], frame["menu_item_key"] = restaurant, item
        frame["weekday"], frame["month"] = index.dayofweek, index.month
        for days in (1, 7, 14, 28):
            frame[f"lag_{days}"] = q.shift(days).to_numpy()
        for days in (7, 28):
            frame[f"mean_{days}"] = (
                q.shift(1).rolling(days, min_periods=days).mean().to_numpy()
            )
        frame["history_days"] = q.shift(1).rolling(28, min_periods=1).count().to_numpy()
        frame["eligible_history"] = frame["history_days"].eq(28)
        frame["label_observed"] = frame["quantity_observed"].notna()
        frames.append(frame.loc[frame["date"].between(start, end)])
    return pd.concat(frames, ignore_index=True)


def select_items(observed):
    """Freeze selection using 2018 history only, before evaluating either holdout.

    Require >=330 recorded days and >=60 complete-history training examples.
    Choose the restaurant with the largest sum of top-three observed-day counts,
    then its three most frequently observed eligible items. Lexical ties are stable.
    """
    history = validate_observed(observed)
    history = history.loc[history["date"] <= SPLITS["train"][1]]
    panel = build_panel(history, "2018-01-01", "2018-12-31")
    panel["usable"] = panel["eligible_history"] & panel["label_observed"]
    ranking = panel.groupby(KEY[:2], as_index=False).agg(
        recorded_days=("label_observed", "sum"),
        usable_training_days=("usable", "sum"),
        recorded_units=("quantity_observed", "sum"),
    )
    eligible = ranking.loc[
        (ranking.recorded_days >= 330) & (ranking.usable_training_days >= 60)
    ]
    eligible = (
        eligible.sort_values(
            ["restaurant_key", "recorded_days", "recorded_units", "menu_item_key"],
            ascending=[True, False, False, True],
        )
        .groupby("restaurant_key", sort=True)
        .head(3)
    )
    scores = eligible.groupby("restaurant_key").recorded_days.sum()
    if scores.empty:
        raise ValueError("No items meet the prespecified training coverage criteria")
    restaurant = min(scores.index, key=lambda key: (-scores[key], key))
    return ranking, eligible.loc[eligible.restaurant_key == restaurant].reset_index(
        drop=True
    )
