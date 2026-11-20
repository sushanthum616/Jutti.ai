"""v3 origin-based 1-7 day features, evaluation and forward forecast, on invented data."""

import json

import numpy as np
import pandas as pd
import pytest

from ml.src.features.takeaway_horizon import FEATURES, HORIZONS, build_horizon_panel
from ml.src.features.takeaway_v2 import select_items
from ml.src.training.train_takeaway_horizon import (
    evaluate,
    forward_forecast,
    weekly_totals,
)


def history(
    items=("a", "b"), restaurants=("r1",), start="2016-11-01", end="2019-07-31"
):
    """Weekday pattern; item `b` skips every third day, so gaps are real zeros."""
    rows = []
    dates = pd.date_range(start, end)
    for r in restaurants:
        for n, item in enumerate(items):
            q = pd.Series(5 + n + 2 * dates.dayofweek, index=dates)
            if n:
                q = q[np.arange(len(dates)) % 3 != 0]
            rows.append(
                pd.DataFrame(
                    {
                        "restaurant_key": r,
                        "menu_item_key": f"{r}:{item}",
                        "date": q.index,
                        "quantity_observed": q.to_numpy(),
                    }
                )
            )
    return pd.concat(rows, ignore_index=True)


def items(frame):
    return frame[["restaurant_key", "menu_item_key"]].drop_duplicates()


def test_features_use_only_data_up_to_the_origin():
    data = history()
    origin = pd.Timestamp("2019-03-06")
    first = build_horizon_panel(data, items(data), origin, origin)
    later = data.date > origin
    data.loc[later, "quantity_observed"] = data.loc[later, "quantity_observed"] * 50
    second = build_horizon_panel(data, items(data), origin, origin)
    pd.testing.assert_frame_equal(first[FEATURES], second[FEATURES])
    assert not first.quantity_observed.equals(second.quantity_observed)
    assert sorted(first.horizon.unique()) == list(HORIZONS)


def test_lags_are_measured_from_the_target_and_never_pass_the_origin():
    data = history(items=("a",))
    origin = pd.Timestamp("2019-03-06")
    panel = build_horizon_panel(data, items(data), origin, origin).set_index("horizon")
    q = data.set_index("date").quantity_observed
    for h in HORIZONS:
        target = origin + pd.Timedelta(days=h)
        assert panel.loc[h, "date"] == target
        assert panel.loc[h, "last_known"] == q[origin]
        assert panel.loc[h, "same_weekday_1w"] == q[target - pd.Timedelta(days=7)]
        assert panel.loc[h, "same_weekday_4w"] == q[target - pd.Timedelta(days=28)]
    # At h = 7 the same weekday last week is the origin day itself.
    assert panel.loc[7, "same_weekday_1w"] == panel.loc[7, "last_known"]


def test_unknown_day_in_the_28_day_window_blocks_the_origin():
    data = history()
    closed = pd.Timestamp("2019-03-01")
    data = data[data.date != closed]
    panel = build_horizon_panel(data, items(data), "2019-02-27", "2019-03-30")
    eligible = panel.groupby("origin_date").eligible_history.all()
    assert eligible[pd.Timestamp("2019-02-28")]
    assert not eligible["2019-03-01":"2019-03-28"].any()
    assert eligible[pd.Timestamp("2019-03-29")]


def test_targets_after_the_data_end_are_unlabelled():
    data = history(end="2019-03-31")
    panel = build_horizon_panel(data, items(data), "2019-03-31", "2019-03-31")
    assert panel.eligible_history.all()
    assert not panel.label_observed.any()


def test_horizon_outside_one_to_seven_is_rejected():
    data = history()
    with pytest.raises(ValueError):
        build_horizon_panel(data, items(data), "2019-03-01", "2019-03-01", (8,))


def test_holdout_values_do_not_fit_model_or_select_configuration():
    data = history(restaurants=("r1", "r2"))
    _, selected = select_items(data, top_n=2)
    report, predictions, artifact = evaluate(data, selected)
    data.loc[data.date >= "2019-04-01", "quantity_observed"] += 500
    altered, _, second = evaluate(data, selected)
    assert report["selected_configuration"] == altered["selected_configuration"]
    assert report["validation_candidates"] == altered["validation_candidates"]
    sample = build_horizon_panel(data, selected, "2018-06-01", "2018-06-10")
    np.testing.assert_array_equal(
        artifact["pipeline"].predict(sample[FEATURES]),
        second["pipeline"].predict(sample[FEATURES]),
    )
    train_end = pd.Timestamp(report["training_target_end"])
    assert train_end <= pd.Timestamp("2018-12-31")
    assert not predictions.duplicated(
        ["restaurant_key", "menu_item_key", "origin_date", "horizon"]
    ).any()
    test = report["evaluation"]["test"]
    assert [row["horizon"] for row in test["by_horizon"]] == list(HORIZONS)
    assert test["weekly_totals"]["rows"] > 0
    json.dumps(report, allow_nan=False)


def test_weekly_totals_skip_incomplete_weeks():
    rows = pd.DataFrame(
        {
            "restaurant_key": "r1",
            "menu_item_key": "r1:a",
            "origin_date": pd.to_datetime(["2019-04-01"] * 7 + ["2019-04-02"] * 6),
            "horizon": list(range(1, 8)) + list(range(1, 7)),
            "quantity_observed": 1.0,
            "baseline_prediction": 2.0,
            "model_prediction": 1.5,
        }
    )
    totals = weekly_totals(rows)
    assert len(totals) == 1
    assert totals.iloc[0][["quantity_observed", "model_prediction"]].tolist() == [
        7.0,
        10.5,
    ]


def test_forward_forecast_covers_next_seven_days_with_display_dates():
    data = history(restaurants=("r1", "r2"), end="2019-08-03")
    _, selected = select_items(data, top_n=2)
    selected = selected.assign(item_name=selected.menu_item_key)
    _, _, artifact = evaluate(data, selected)
    forecast = forward_forecast(data, selected, artifact["pipeline"], "2026-11-14")
    assert len(forecast) == 2 * 2 * 7
    assert forecast.origin_date.eq(pd.Timestamp("2019-08-03")).all()
    saturday = forecast.loc[forecast.target_weekday == "Saturday"]
    assert saturday.horizon.eq(7).all()
    assert saturday.display_date.astype(str).eq("2026-11-21").all()
    assert (forecast.model_prediction >= 0).all()
