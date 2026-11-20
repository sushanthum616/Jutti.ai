"""v2 active-day zero-fill, selection, evaluation and demo report, on invented data."""

import json

import numpy as np
import pandas as pd
import pytest

from ml.src.demo_sales_report import (
    model_summary,
    restaurant_daily,
    summarize,
    week_offset,
)
from ml.src.features.takeaway_v2 import FEATURES, build_active_panel, select_items
from ml.src.training.train_takeaway_v2 import evaluate


def history(
    items=("a", "b", "c"), restaurants=("r1",), start="2016-12-01", end="2019-07-31"
):
    """Item `a` sells daily; others skip every third day, so gaps are real zeros."""
    rows = []
    dates = pd.date_range(start, end)
    for r in restaurants:
        for n, item in enumerate(items):
            q = pd.Series(5 + n + dates.dayofweek, index=dates)
            if n:
                q = q[np.arange(len(dates)) % 3 != n % 3]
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


def test_unsold_item_on_active_day_is_zero_but_inactive_day_stays_unknown():
    data = history(start="2018-01-01", end="2018-03-31")
    closed = pd.Timestamp("2018-02-10")
    data = data[data.date != closed]  # no item recorded: restaurant inactive
    panel = build_active_panel(data, items(data), "2018-02-01", "2018-03-31")
    b = panel[panel.menu_item_key == "r1:b"].set_index("date")
    gap = b.index[(b.quantity_observed == 0)]
    assert len(gap) > 0, "skipped days on active days must become zero"
    assert np.isnan(b.loc[closed, "quantity_observed"])
    assert not b.loc["2018-02-11":"2018-03-10", "eligible_history"].any()
    assert b.loc["2018-03-11", "eligible_history"]


def test_days_before_first_recorded_sale_stay_unknown():
    data = history(start="2018-01-01", end="2018-03-31")
    late = data.menu_item_key == "r1:c"
    data = data[~late | (data.date >= "2018-03-01")]
    panel = build_active_panel(data, items(data), "2018-02-01", "2018-03-31")
    c = panel[panel.menu_item_key == "r1:c"].set_index("date")
    assert c.loc[:"2018-02-28", "quantity_observed"].isna().all()


def test_features_do_not_read_target_or_future():
    data = history()
    target = pd.Timestamp("2019-01-01")
    first = build_active_panel(data, items(data), target, target)
    data.loc[data.date >= target, "quantity_observed"] = 10000
    second = build_active_panel(data, items(data), target, target)
    pd.testing.assert_frame_equal(first[FEATURES], second[FEATURES])


def test_selection_is_top_n_per_restaurant_and_ignores_holdouts():
    data = history(items=("a", "b", "c", "d"), restaurants=("r1", "r2"))
    _, first = select_items(data, top_n=2)
    assert first.groupby("restaurant_key").size().to_dict() == {"r1": 2, "r2": 2}
    data.loc[data.date >= "2019-01-01", "quantity_observed"] = 999999
    _, second = select_items(data, top_n=2)
    pd.testing.assert_frame_equal(first, second)


def test_rarely_sold_item_is_not_selected():
    data = history(items=("a", "b"))
    rare = (data.menu_item_key == "r1:b") & (data.date.dt.day % 5 != 0)
    _, selected = select_items(data[~rare], top_n=5)
    assert selected.menu_item_key.tolist() == ["r1:a"]


def test_holdout_values_do_not_fit_model_or_select_configuration():
    data = history(restaurants=("r1", "r2"))
    _, selected = select_items(data, top_n=3)
    report, predictions, _, artifact = evaluate(data, selected)
    data.loc[data.date >= "2019-04-01", "quantity_observed"] += 500
    altered, _, panel, second = evaluate(data, selected)
    assert report["selected_configuration"] == altered["selected_configuration"]
    assert report["validation_candidates"] == altered["validation_candidates"]
    sample = panel.loc[panel.date < "2019-01-01"].dropna(subset=FEATURES).iloc[:30]
    np.testing.assert_array_equal(
        artifact["pipeline"].predict(sample[FEATURES]),
        second["pipeline"].predict(sample[FEATURES]),
    )
    assert not predictions.duplicated(["restaurant_key", "menu_item_key", "date"]).any()
    assert (predictions.quantity_observed == 0).any()
    assert report["production_ready"] is False
    json.dumps(report, allow_nan=False)


def test_week_offset_keeps_weekday_and_rejects_others():
    assert week_offset("2019-08-03", "2026-11-14") == 380 * 7
    with pytest.raises(ValueError):
        week_offset("2019-08-03", "2026-11-15")
    with pytest.raises(ValueError):
        week_offset("2019-08-03", "2019-07-27")


def test_report_windows_and_counts_use_source_dates_but_show_display_dates():
    lines = pd.DataFrame(
        {
            "restaurant_key": "r1",
            "order_key": ["o1", "o1", "o2", "o3"],
            "order_date": ["2019-07-27", "2019-07-27", "2019-08-03", "2019-08-03"],
            "quantity": [1, 2, 1, 4],
            "line_amount": [1.5, 3.0, 2.0, 8.0],
        }
    )
    daily = restaurant_daily(lines)
    assert daily.orders.tolist() == [1, 2]
    item_rows = pd.DataFrame(
        {
            "restaurant_key": "r1",
            "date": pd.to_datetime(["2019-07-27", "2019-08-03"]),
            "item_name": "Naan",
            "units": [3, 5],
        }
    )
    end = pd.Timestamp("2019-08-03")
    (section,) = summarize(daily, item_rows, end, week_offset(end, "2026-11-14"), 2)
    assert section["last_7_days"]["end"] == "2026-11-14"
    assert section["last_7_days"]["orders"] == 2
    assert section["previous_7_days"]["units"] == 3
    assert section["change_percent"]["orders"] == 100.0
    assert section["same_weekday_history"][-1] == {
        "date": "2026-11-14",
        "recorded": True,
        "orders": 2,
        "units": 5,
        "amount": 10.0,
    }
    assert section["top_items_last_7_days"][0]["change_percent"] == pytest.approx(66.7)


def test_model_summary_reports_shifted_test_period():
    evaluation = {
        "model_version": "m",
        "selected_items": [{}, {}],
        "splits": {"test": ["2019-04-01", "2019-07-31"]},
        "evaluation": {
            "test": {
                "rows": 10,
                "baseline": {"mae_units": 2.0},
                "model": {"mae_units": 1.5},
                "by_item": [
                    {"baseline": {"mae_units": 2.0}, "model": {"mae_units": 1.0}},
                    {"baseline": {"mae_units": 1.0}, "model": {"mae_units": 1.2}},
                ],
            }
        },
    }
    summary = model_summary(evaluation, 7)
    assert summary["test_period_display"] == ["2019-04-08", "2019-08-07"]
    assert summary["mae_reduction_percent"] == 25.0
    assert summary["items_beating_baseline"] == 1
