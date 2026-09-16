"""Golden cases for chronological evaluation, series isolation and leakage."""

import numpy as np
import pandas as pd
import pytest

from ml.src.evaluation.baseline import evaluate_baseline, render_report
from ml.src.evaluation.metrics import forecast_metrics
from ml.src.training.seasonal_naive import previous_week_predictions


def weekly_sales(days=42, restaurant=1, item=1, offset=0):
    return pd.DataFrame(
        {
            "restaurant_id": restaurant,
            "menu_item_id": item,
            "date": pd.date_range("2025-01-01", periods=days).strftime("%Y-%m-%d"),
            "quantity_sold": [offset + day % 7 for day in range(days)],
            "is_synthetic": True,
        }
    )


def test_perfect_weekly_pattern_has_zero_error():
    report, predictions = evaluate_baseline(weekly_sales(), 7, 7)
    assert report["history"] == {"start": "2025-01-01", "end": "2025-01-28"}
    assert report["splits"]["validation"]["start"] == "2025-01-29"
    assert report["splits"]["validation"]["end"] == "2025-02-04"
    assert report["splits"]["test"]["start"] == "2025-02-05"
    assert report["splits"]["test"]["end"] == "2025-02-11"
    for split in report["splits"].values():
        assert split["rows"] == 7
        assert split["mae_units"] == 0
        assert split["wape_percent"] == 0
    assert len(predictions) == 14
    assert (predictions["source_date"] < predictions["forecast_origin"]).all()
    assert (predictions["forecast_origin"] < predictions["date"]).all()


def test_exact_calendar_lag_on_shuffled_multiple_series():
    sales = pd.concat(
        [
            weekly_sales(),
            weekly_sales(item=2, offset=100),
            weekly_sales(restaurant=2, offset=200),
        ]
    ).sample(frac=1, random_state=42)
    report, predictions = evaluate_baseline(sales, 7, 7)
    assert report["item_series"] == 3
    assert report["splits"]["test"]["mae_units"] == 0
    assert (
        predictions["date"] - predictions["source_date"] == pd.Timedelta(days=7)
    ).all()


def test_current_and_future_actuals_do_not_change_a_targets_prediction():
    sales = weekly_sales()
    cutoff = "2025-02-05"
    original = previous_week_predictions(sales)
    sales.loc[sales["date"] >= cutoff, "quantity_sold"] = 999
    changed = previous_week_predictions(sales)
    before_or_at_target = original["date"] <= pd.Timestamp(cutoff)
    pd.testing.assert_series_equal(
        original.loc[before_or_at_target, "predicted_quantity"],
        changed.loc[before_or_at_target, "predicted_quantity"],
    )


def test_earlier_holdout_actuals_become_available_to_later_daily_forecasts():
    sales = weekly_sales(days=49)
    sales.loc[sales["date"] == "2025-02-05", "quantity_sold"] = 123
    _, predictions = evaluate_baseline(sales, 7, 14)
    later = predictions.loc[predictions["date"] == "2025-02-12"].iloc[0]
    assert later["split"] == "test"
    assert later["predicted_quantity"] == 123
    assert later["source_date"] == pd.Timestamp("2025-02-05")


def test_warmup_stays_unknown_and_large_integer_predictions_remain_exact():
    sales = weekly_sales(days=14)
    sales["quantity_sold"] = 2**53 + 1
    predictions = previous_week_predictions(sales)
    assert predictions.iloc[:7]["predicted_quantity"].isna().all()
    assert (predictions.iloc[7:]["predicted_quantity"] == 2**53 + 1).all()


def test_known_metric_values_include_zero_actual_days():
    metrics = forecast_metrics([0, 10, 20], [5, 8, 23])
    assert metrics["mae_units"] == pytest.approx(10 / 3)
    assert metrics["wape_percent"] == pytest.approx(100 / 3)
    assert metrics["zero_actual_rows"] == 1


def test_zero_total_sales_has_defined_mae_but_undefined_wape():
    metrics = forecast_metrics([0, 0], [2, 4])
    assert metrics["mae_units"] == 3
    assert metrics["wape_percent"] is None
    sales = weekly_sales()
    sales["quantity_sold"] = 0
    report, _ = evaluate_baseline(sales, 7, 7)
    assert "undefined (zero actual sales)" in render_report(report)


@pytest.mark.parametrize(
    ("actual", "predicted"),
    [
        ([], []),
        ([1], [1, 2]),
        ([np.nan], [1]),
        ([1], [np.inf]),
        ([-1], [1]),
        ([1], [-1]),
    ],
)
def test_rejects_invalid_metric_inputs(actual, predicted):
    with pytest.raises(ValueError):
        forecast_metrics(actual, predicted)


@pytest.mark.parametrize(("validation_days", "test_days"), [(0, 7), (7, 0), (-1, 7)])
def test_holdouts_must_have_positive_duration(validation_days, test_days):
    with pytest.raises(ValueError, match="positive"):
        evaluate_baseline(weekly_sales(), validation_days, test_days)


def test_rejects_insufficient_history_and_unequal_series_coverage():
    with pytest.raises(ValueError, match="history"):
        evaluate_baseline(weekly_sales(days=20), 7, 7)
    unequal = pd.concat([weekly_sales(), weekly_sales(days=41, item=2)])
    with pytest.raises(ValueError, match="coverage"):
        evaluate_baseline(unequal, 7, 7)


def test_rejects_missing_days_instead_of_skipping_difficult_predictions():
    with pytest.raises(ValueError, match="missing item-days"):
        evaluate_baseline(weekly_sales().drop(index=30), 7, 7)
