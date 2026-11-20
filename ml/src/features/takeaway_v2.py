"""Active-day features for the widened takeaway experiment (v2).

v1 treats every item-day without a recorded line as unknown, which leaves only
the three most frequently sold items with enough complete history. v2 adds one
stated assumption: on a day when the restaurant recorded at least one order
line (an "active day"), an item with no recorded line sold zero. Days on which
the restaurant recorded nothing stay unknown, as do days before an item's first
recorded sale. Splits, lags and the 28-day history rule are unchanged from v1.
"""

import pandas as pd

from ml.src.features.takeaway import KEY, SPLITS, validate_observed

FEATURE_VERSION = "takeaway-active-zero-28d-v2"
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
CATEGORICAL = ["restaurant_key", "menu_item_key"]
FEATURES = [*CATEGORICAL, *NUMERIC]
SELECTION_PERIOD = ("2018-01-01", "2018-12-31")
DEFAULT_TOP_N = 20
MIN_SELL_RATE = 0.5
MIN_USABLE_TRAINING_DAYS = 60
HISTORY_DAYS = 28


def active_days(observed):
    """Dates on which each restaurant recorded any order line, across all items."""
    return {
        restaurant: pd.DatetimeIndex(group.date.unique())
        for restaurant, group in observed.groupby("restaurant_key", sort=True)
    }


def active_series(observed, items, start, end):
    """{(restaurant, item): daily quantity over [start, end]}; NaN means unknown.

    `observed` must contain every item of each restaurant, because active days
    are derived from all recorded lines, not just from the requested items.
    Unsold items on active days are zero; other unrecorded days stay NaN.
    """
    observed = validate_observed(observed)
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if start > end:
        raise ValueError("Start must precede end")
    active = active_days(observed)
    first_seen = observed.groupby(KEY[:2]).date.min()
    recorded = dict(tuple(observed.groupby(KEY[:2], sort=True)))
    index = pd.date_range(start, end)
    result = {}
    for restaurant, item in items[KEY[:2]].drop_duplicates().itertuples(index=False):
        if (restaurant, item) not in recorded:
            raise ValueError(f"No recorded history for {restaurant} / {item}")
        sold = recorded[(restaurant, item)].set_index("date")["quantity_observed"]
        q = sold.reindex(index).astype("float64")
        known = index.isin(active[restaurant]) & (
            index >= first_seen[(restaurant, item)]
        )
        result[(restaurant, item)] = q.where(~(known & q.isna()), 0.0)
    if not result:
        raise ValueError("No items requested")
    return result


def build_active_panel(observed, items, start, end):
    """Calendar panel for `items`, zero-filled only on known active days.

    Eligibility still requires all previous 28 calendar days to be known.
    """
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if start > end:
        raise ValueError("Start must precede end")
    history_start = start - pd.Timedelta(days=HISTORY_DAYS)
    frames = []
    for (restaurant, item), q in active_series(
        observed, items, history_start, end
    ).items():
        index = q.index
        frame = pd.DataFrame({"date": index, "quantity_observed": q.to_numpy()})
        frame["restaurant_key"], frame["menu_item_key"] = restaurant, item
        frame["weekday"], frame["month"] = index.dayofweek, index.month
        for days in (1, 7, 14, 28):
            frame[f"lag_{days}"] = q.shift(days).to_numpy()
        for days in (7, 28):
            frame[f"mean_{days}"] = (
                q.shift(1).rolling(days, min_periods=days).mean().to_numpy()
            )
        frame["history_days"] = (
            q.shift(1).rolling(HISTORY_DAYS, min_periods=1).count().to_numpy()
        )
        frame["eligible_history"] = frame["history_days"].eq(HISTORY_DAYS)
        frame["label_observed"] = frame["quantity_observed"].notna()
        frames.append(frame.loc[frame["date"].between(start, end)])
    return pd.concat(frames, ignore_index=True)


def select_items(observed, top_n=DEFAULT_TOP_N):
    """Freeze selection from 2018 history only, before either holdout.

    Per restaurant: keep items sold on at least half of the restaurant's 2018
    active days with at least 60 usable training examples, then take the
    `top_n` by 2018 recorded units. Lexical ties are stable.
    """
    if top_n < 1:
        raise ValueError("top_n must be positive")
    history = validate_observed(observed)
    history = history.loc[history["date"] <= SPLITS["train"][1]]
    start, end = SELECTION_PERIOD
    year = history.loc[history["date"].between(start, end)]
    if year.empty:
        raise ValueError("No recorded history in the selection period")
    open_days = year.groupby("restaurant_key").date.nunique()
    ranking = year.groupby(KEY[:2], as_index=False).agg(
        sold_days=("date", "nunique"), recorded_units=("quantity_observed", "sum")
    )
    ranking["active_days"] = ranking.restaurant_key.map(open_days)
    ranking["sell_rate"] = ranking.sold_days / ranking.active_days
    frequent = ranking.loc[ranking.sell_rate >= MIN_SELL_RATE]
    if frequent.empty:
        raise ValueError("No items meet the prespecified selling-frequency criterion")
    panel = build_active_panel(history, frequent, start, end)
    usable = (
        (panel.eligible_history & panel.label_observed)
        .groupby([panel.restaurant_key, panel.menu_item_key])
        .sum()
        .rename("usable_training_days")
        .reset_index()
    )
    ranking = ranking.merge(usable, on=KEY[:2], how="left", validate="one_to_one")
    ranking["usable_training_days"] = (
        ranking["usable_training_days"].fillna(0).astype("int64")
    )
    eligible = ranking.loc[
        (ranking.sell_rate >= MIN_SELL_RATE)
        & (ranking.usable_training_days >= MIN_USABLE_TRAINING_DAYS)
    ]
    if eligible.empty:
        raise ValueError("No items meet the prespecified training coverage criteria")
    selected = (
        eligible.sort_values(
            ["restaurant_key", "recorded_units", "menu_item_key"],
            ascending=[True, False, True],
        )
        .groupby("restaurant_key", sort=True)
        .head(top_n)
        .reset_index(drop=True)
    )
    return ranking, selected
