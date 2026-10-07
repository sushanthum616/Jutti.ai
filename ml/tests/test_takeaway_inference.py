"""The new research adapter must not bypass existing forecast safeguards."""

import joblib
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from ml.src.features.takeaway import select_items
from ml.src.takeaway_inference import TakeawayExperimentService, TakeawayForecastError
from ml.src.training.train_takeaway import evaluate


@pytest.fixture
def saved(tmp_path):
    dates = pd.date_range("2017-01-01", "2019-07-31")
    data = pd.DataFrame(
        {
            "restaurant_key": "example_r",
            "menu_item_key": "example_item",
            "date": dates,
            "quantity_observed": 10 + dates.dayofweek,
        }
    )
    _, selected = select_items(data)
    _, predictions, _, artifact = evaluate(data, selected)
    path = tmp_path / "research.joblib"
    joblib.dump(artifact, path)
    return path, data, predictions, artifact


def test_inference_replays_evaluation_without_fitting_and_copies_history(
    saved, monkeypatch
):
    path, data, predictions, _ = saved
    target = "2019-07-31"
    supplied = data[data.date < target].copy()
    service = TakeawayExperimentService(path, "example_r", supplied)
    supplied.loc[:, "quantity_observed"] = 9000

    def no_fit(*args, **kwargs):
        raise AssertionError("Inference must not train")

    monkeypatch.setattr(Pipeline, "fit", no_fit)
    result = service.forecast(target, "example_item")
    expected = predictions.loc[
        predictions.date == target, f"{result['method']}_prediction"
    ].iloc[0]
    assert result["predicted_recorded_quantity"] == pytest.approx(expected)
    assert (
        result["context"]["research_only"] and not result["context"]["production_ready"]
    )
    assert "menu_item_id" not in result


@pytest.mark.parametrize(
    "target", ["2026-10-06", "2019-07-31", "2019-03-31", "20190801", "invalid"]
)
def test_stale_future_in_sample_or_invalid_date_rejected(saved, target):
    path, data, _, _ = saved
    service = TakeawayExperimentService(path, "example_r", data)
    with pytest.raises(TakeawayForecastError):
        service.forecast(target, "example_item")


def test_unknown_identity_and_missing_history_rejected(saved):
    path, data, _, _ = saved
    with pytest.raises(TakeawayForecastError, match="Restaurant"):
        TakeawayExperimentService(path, "other_r", data)
    service = TakeawayExperimentService(
        path, "example_r", data[data.date != "2019-07-15"]
    )
    with pytest.raises(TakeawayForecastError, match="Unknown"):
        service.forecast("2019-08-01", "other_item")
    with pytest.raises(TakeawayForecastError, match="28 consecutive"):
        service.forecast("2019-08-01", "example_item")


def test_unvalidated_item_is_not_served(saved):
    path, data, _, artifact = saved
    artifact["metadata"]["selected_items"].append(
        {"restaurant_key": "example_r", "menu_item_key": "unvalidated"}
    )
    artifact["metadata"]["evaluation"]["validation"]["by_item"].append(
        {"restaurant_key": "example_r", "menu_item_key": "unvalidated", "rows": 0}
    )
    joblib.dump(artifact, path)
    service = TakeawayExperimentService(path, "example_r", data)
    with pytest.raises(TakeawayForecastError, match="no eligible validation"):
        service.forecast("2019-08-01", "unvalidated")


@pytest.mark.parametrize("change", ["feature_version", "runtime", "target"])
def test_incompatible_artifact_rejected(saved, change):
    path, data, _, artifact = saved
    artifact["metadata"][change] = (
        {"scikit-learn": "wrong"} if change == "runtime" else "wrong"
    )
    joblib.dump(artifact, path)
    with pytest.raises(TakeawayForecastError):
        TakeawayExperimentService(path, "example_r", data)


def test_validation_selected_baseline_is_honored(saved):
    path, data, _, artifact = saved
    artifact["metadata"]["preferred_method_on_validation"] = "baseline"
    joblib.dump(artifact, path)
    result = TakeawayExperimentService(path, "example_r", data).forecast(
        "2019-08-01", "example_item"
    )
    assert result["method"] == "baseline"
    assert result["predicted_recorded_quantity"] == 13
