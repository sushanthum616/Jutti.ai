"""Feature, chronological model-selection and saved-inference checks."""

import joblib
import numpy as np
import pandas as pd
import pytest

from ml.src.data.generate_sample import generate_sample
from ml.src.features.demand import FEATURE_COLUMNS, build_features
from ml.src.training.train_demand import train_and_evaluate


def test_features_have_known_historical_values_and_leave_warmup_empty():
    sales = generate_sample(days=35)
    sales = sales.loc[sales["menu_item_id"] == 1].copy()
    sales["quantity_sold"] = np.arange(35)
    frame = build_features(sales)
    row = frame.iloc[28]
    assert row["lag_1"] == 27
    assert row["lag_7"] == 21
    assert row["lag_14"] == 14
    assert row["lag_28"] == 0
    assert row["mean_previous_7"] == 24
    assert row["mean_previous_28"] == 13.5
    assert row["mean_previous_4_same_weekdays"] == 10.5
    assert frame.iloc[:28]["lag_28"].isna().all()
    assert "quantity_sold" not in FEATURE_COLUMNS
    assert "is_synthetic" not in FEATURE_COLUMNS


def test_features_do_not_change_when_current_and_future_labels_change():
    sales = generate_sample(days=70)
    original = build_features(sales)
    cutoff = "2025-02-15"
    sales.loc[sales["date"] >= cutoff, "quantity_sold"] = 10000
    changed = build_features(sales)
    mask = original["date"] <= cutoff
    pd.testing.assert_frame_equal(
        original.loc[mask, FEATURE_COLUMNS], changed.loc[mask, FEATURE_COLUMNS]
    )


def test_features_are_isolated_by_restaurant_and_item_even_when_shuffled():
    sales = generate_sample(days=35)
    first = sales.loc[sales["menu_item_id"] == 1].copy()
    first["quantity_sold"] = 10
    other_item = first.assign(menu_item_id=2, quantity_sold=20)
    other_restaurant = first.assign(restaurant_id=2, quantity_sold=30)
    frame = build_features(
        pd.concat([first, other_item, other_restaurant]).sample(frac=1, random_state=5)
    )
    for (restaurant, item), value in [((1, 1), 10), ((1, 2), 20), ((2, 1), 30)]:
        row = frame.loc[
            (frame["restaurant_id"] == restaurant) & (frame["menu_item_id"] == item)
        ].iloc[-1]
        assert row["lag_28"] == value
        assert row["mean_previous_28"] == value


@pytest.fixture(scope="module")
def experiment():
    sales = generate_sample(days=112)
    return sales, train_and_evaluate(sales, validation_days=14, test_days=14)


def test_selection_uses_validation_and_scores_identical_rows(experiment):
    _, (report, predictions, _) = experiment
    best = min(
        report["validation_candidates"],
        key=lambda candidate: candidate["validation"]["mae_units"],
    )
    assert report["selected_configuration"] == best["configuration"]
    assert (
        report["training"]["last_label_date"] < report["splits"]["validation"]["start"]
    )
    assert report["splits"]["validation"]["end"] < report["splits"]["test"]["start"]
    assert report["training"]["rows"] == (112 - 28 - 28) * 5
    for split in report["splits"].values():
        assert split["baseline"]["rows"] == split["model"]["rows"] == 70
    assert len(predictions) == 140
    assert np.isfinite(predictions["model_prediction"]).all()
    assert (predictions["model_prediction"] >= 0).all()


def test_test_labels_cannot_change_selection_or_fitted_model(experiment):
    sales, (original, _, artifact) = experiment
    changed = sales.copy()
    changed.loc[
        changed["date"] >= original["splits"]["test"]["start"], "quantity_sold"
    ] = 10000
    report, _, changed_artifact = train_and_evaluate(changed, 14, 14)
    assert report["selected_configuration"] == original["selected_configuration"]
    assert report["validation_candidates"] == original["validation_candidates"]
    features = build_features(sales).dropna(subset=FEATURE_COLUMNS)[FEATURE_COLUMNS]
    np.testing.assert_array_equal(
        artifact["pipeline"].predict(features),
        changed_artifact["pipeline"].predict(features),
    )


def test_repeat_training_and_saved_model_reproduce_predictions(experiment, tmp_path):
    sales, (original, original_predictions, artifact) = experiment
    repeat, repeated_predictions, _ = train_and_evaluate(sales, 14, 14)
    assert repeat == original
    pd.testing.assert_frame_equal(original_predictions, repeated_predictions)
    target = tmp_path / "model.joblib"
    joblib.dump(artifact, target)
    restored = joblib.load(target)
    features = (
        build_features(sales).dropna(subset=FEATURE_COLUMNS)[FEATURE_COLUMNS].tail(10)
    )
    np.testing.assert_array_equal(
        restored["pipeline"].predict(features), artifact["pipeline"].predict(features)
    )
    assert restored["metadata"]["feature_version"] == original["feature_version"]


def test_unseen_menu_item_is_rejected_instead_of_silently_encoded(experiment):
    sales, (_, _, artifact) = experiment
    features = (
        build_features(sales)
        .dropna(subset=FEATURE_COLUMNS)[FEATURE_COLUMNS]
        .tail(1)
        .copy()
    )
    features["menu_item_id"] = 999
    with pytest.raises(ValueError, match="unknown categories"):
        artifact["pipeline"].predict(features)


def test_short_history_is_rejected_before_training():
    with pytest.raises(ValueError, match="usable training days"):
        train_and_evaluate(generate_sample(days=69), 7, 7)
