"""Offline comparison checks using invented recorded quantities only."""

import numpy as np
import pandas as pd
import pytest

from ml.src.features.takeaway import FEATURES, KEY, NUMERIC, build_panel
from ml.src.training.compare_takeaway import CANDIDATES, choose_method, evaluate, run
from ml.src.training.train_takeaway import eligible_rows


def history():
    dates = pd.date_range("2017-01-01", "2019-07-31")
    rows = []
    for item, offset in (("pilau", 0), ("papadum", 3)):
        eligible_dates = dates
        if item == "papadum":
            eligible_dates = dates[(dates < "2019-01-01") | (dates > "2019-03-31")]
        rows.append(
            pd.DataFrame(
                {
                    "restaurant_key": "source_r",
                    "menu_item_key": item,
                    "date": eligible_dates,
                    "quantity_observed": 10 + offset + eligible_dates.dayofweek,
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def selected():
    return pd.DataFrame(
        {
            "restaurant_key": ["source_r", "source_r"],
            "menu_item_key": ["pilau", "papadum"],
        }
    )


def test_comparison_uses_one_key_set_and_reports_zero_validation_coverage():
    report, predictions, fitted = evaluate(history(), selected())
    assert set(report["evaluation"]) == {"validation", "test"}
    assert not predictions.duplicated(KEY).any()
    assert predictions[[f"{name}_prediction" for name in CANDIDATES]].ge(0).all().all()
    papadum = next(
        row
        for row in report["evaluation"]["validation"]["by_item"]
        if row["menu_item_key"] == "papadum"
    )
    assert papadum["rows"] == 0
    assert all(metric is None for metric in papadum["metrics"].values())
    assert (
        next(
            row
            for row in report["coverage"]
            if row["split"] == "validation" and row["menu_item_key"] == "papadum"
        )["scored_days"]
        == 0
    )
    assert report["training_label_end"] == "2018-12-31"

    panel = build_panel(history(), "2017-01-01", "2019-07-31")
    train = eligible_rows(panel, "train")
    scaler = fitted["ridge"].named_steps["features"].named_transformers_["numeric"]
    np.testing.assert_allclose(scaler.mean_, train[NUMERIC].mean().to_numpy())


def test_holdout_labels_never_fit_or_choose_models():
    original = history()
    report, _, fitted = evaluate(original, selected())
    altered = original.copy()
    altered.loc[altered.date >= "2019-04-01", "quantity_observed"] = 9999
    second, _, changed_models = evaluate(altered, selected())
    assert (
        report["selected_method_on_validation"]
        == second["selected_method_on_validation"]
    )
    assert report["evaluation"]["validation"] == second["evaluation"]["validation"]
    sample = build_panel(original, "2018-10-01", "2018-10-30")[FEATURES]
    for name in ("ridge", "rf", "hgb"):
        np.testing.assert_allclose(
            fitted[name].predict(sample), changed_models[name].predict(sample)
        )


def test_exact_validation_mae_ties_follow_frozen_order():
    equal = {name: {"mae_units": 2.0} for name in CANDIDATES}
    assert choose_method(equal) == "baseline"
    equal["baseline"]["mae_units"] = 3.0
    assert choose_method(equal) == "ridge"


def test_existing_output_is_refused_before_source_is_read(tmp_path):
    output = tmp_path / "existing"
    output.mkdir()
    with pytest.raises(FileExistsError):
        run(tmp_path / "missing-source", output)
