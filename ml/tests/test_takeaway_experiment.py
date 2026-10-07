"""Temporal integrity tests using invented order quantities."""

import numpy as np
import pandas as pd
import pytest

from ml.src.features.takeaway import (
    FEATURES,
    build_panel,
    select_items,
    validate_observed,
)
from ml.src.training.train_takeaway import evaluate


def history(start="2017-01-01", end="2019-07-31"):
    dates = pd.date_range(start, end)
    return pd.DataFrame(
        {
            "restaurant_key": "example_r",
            "menu_item_key": "example_item",
            "date": dates,
            "quantity_observed": 10 + dates.dayofweek,
        }
    )


def test_calendar_lags_and_features_do_not_read_target_or_future():
    data = history()
    target = pd.Timestamp("2019-01-01")
    first = build_panel(data, target, target)
    data.loc[data.date >= target, "quantity_observed"] = 10000
    second = build_panel(data, target, target)
    pd.testing.assert_frame_equal(first[FEATURES], second[FEATURES])
    assert first.lag_7.iloc[0] == 11
    assert first.eligible_history.iloc[0]


def test_missing_day_stays_unknown_and_invalidates_28_calendar_days():
    data = history("2018-01-01", "2018-03-31")
    data = data[data.date != "2018-02-01"]
    panel = build_panel(data, "2018-02-01", "2018-03-02").set_index("date")
    assert np.isnan(panel.loc["2018-02-01", "quantity_observed"])
    assert panel.loc["2018-02-01", "eligible_history"]
    assert not panel.loc["2018-02-02":"2018-03-01", "eligible_history"].any()
    assert panel.loc["2018-03-02", "eligible_history"]


def test_selection_ignores_all_holdout_values():
    data = history()
    _, first = select_items(data)
    data.loc[data.date >= "2019-01-01", "quantity_observed"] = 999999
    more = history("2019-01-01", "2019-07-31").assign(menu_item_key="new_holdout_item")
    _, second = select_items(pd.concat([data, more], ignore_index=True))
    pd.testing.assert_frame_equal(first, second)


@pytest.mark.parametrize(
    "fault", ["duplicate", "negative", "fractional", "infinite", "zero"]
)
def test_bad_history_is_rejected(fault):
    data = history().astype({"quantity_observed": "float64"})
    if fault == "duplicate":
        data = pd.concat([data, data.iloc[:1]], ignore_index=True)
    else:
        data.loc[0, "quantity_observed"] = {
            "negative": -1,
            "fractional": 1.5,
            "infinite": np.inf,
            "zero": 0,
        }[fault]
    with pytest.raises(ValueError):
        validate_observed(data)


def test_holdout_values_do_not_fit_model_or_select_configuration():
    data = history()
    _, selected = select_items(data)
    report, predictions, panel, artifact = evaluate(data, selected)
    data.loc[data.date >= "2019-04-01", "quantity_observed"] = 9999
    altered, _, _, second = evaluate(data, selected)
    assert report["selected_configuration"] == altered["selected_configuration"]
    assert report["validation_candidates"] == altered["validation_candidates"]
    sample = panel.loc[panel.eligible_history, FEATURES].iloc[:30]
    np.testing.assert_array_equal(
        artifact["pipeline"].predict(sample), second["pipeline"].predict(sample)
    )
    assert not predictions.duplicated(["restaurant_key", "menu_item_key", "date"]).any()
    assert report["training_label_end"] == "2018-12-31"


def test_coverage_accounts_for_every_calendar_day():
    data = history()
    _, selected = select_items(data)
    data = data[data.date != "2019-05-01"]
    report, predictions, _, _ = evaluate(data, selected)
    for row in report["coverage"]:
        assert (
            row["calendar_days"]
            == row["scored_days"]
            + row["unknown_label_days"]
            + row["observed_label_insufficient_history_days"]
        )
    test = predictions[predictions.split == "test"]
    assert not test.date.between("2019-05-01", "2019-05-29").any()
    assert len(test) == 122 - 29
