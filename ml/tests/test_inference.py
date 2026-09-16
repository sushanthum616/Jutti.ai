"""Saved-model inference parity, input errors and no-retraining guarantees."""

import hashlib
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from ml.src.data.generate_sample import generate_sample
from ml.src.features.demand import (
    FEATURE_COLUMNS,
    build_features,
    build_next_day_features,
)
from ml.src.inference import ForecastError, ForecastService
from ml.src.training.train_demand import train_and_evaluate


@pytest.fixture(scope="module")
def saved_model(tmp_path_factory):
    directory = tmp_path_factory.mktemp("forecast-model")
    sales = generate_sample(days=112)
    report, predictions, artifact = train_and_evaluate(sales, 14, 14)
    path = directory / "model.joblib"
    joblib.dump(artifact, path)
    return path, sales, report, predictions, artifact


def test_live_features_match_backtest_features_without_target_label(saved_model):
    _, sales, _, _, _ = saved_model
    target = date(2025, 4, 15)
    history = sales.loc[sales["date"] < target.isoformat()]
    actual = build_next_day_features(history, target, 1, 2)
    offline = build_features(sales)
    expected = offline.loc[
        (offline["date"] == pd.Timestamp(target)) & (offline["menu_item_id"] == 2),
        FEATURE_COLUMNS,
    ]
    np.testing.assert_allclose(
        actual.to_numpy(dtype=float), expected.to_numpy(dtype=float)
    )


def test_inference_matches_saved_holdout_prediction_without_fit_or_writes(
    saved_model, monkeypatch
):
    path, sales, _, predictions, _ = saved_model
    target = "2025-04-15"
    history = sales.loc[sales["date"] < target].copy()
    before = history.copy(deep=True)
    artifact_hash = hashlib.sha256(path.read_bytes()).hexdigest()

    def forbid_fit(*args, **kwargs):
        raise AssertionError("Inference must never call fit")

    monkeypatch.setattr(Pipeline, "fit", forbid_fit)
    service = ForecastService(path, 1, history)
    result = service.forecast_demand(target, 2)
    expected = predictions.loc[
        (predictions["date"] == target) & (predictions["menu_item_id"] == 2),
        "model_prediction",
    ].iloc[0]
    assert result.predicted_quantity == pytest.approx(expected)
    assert set(result.to_dict()) == {
        "date",
        "menu_item_id",
        "predicted_quantity",
        "model_version",
    }
    assert result.date == target
    assert service.forecast_demand(target, 2) == result
    pd.testing.assert_frame_equal(history, before)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == artifact_hash


def test_load_once_and_copy_snapshot(saved_model, monkeypatch):
    path, sales, _, _, _ = saved_model
    loads = []
    original_load = joblib.load

    def tracked_load(path):
        loads.append(path)
        return original_load(path)

    monkeypatch.setattr(joblib, "load", tracked_load)
    history = sales.copy()
    service = ForecastService(path, 1, history)
    result = service.forecast_demand("2025-04-23", 1)
    history["quantity_sold"] = 9999
    assert service.forecast_demand("2025-04-23", 1) == result
    assert len(loads) == 1


@pytest.mark.parametrize("target", ["2025-04-22", "2025-04-24", "2026-01-01"])
def test_rejects_target_with_current_future_or_stale_history(saved_model, target):
    path, sales, _, _, _ = saved_model
    with pytest.raises(ForecastError, match="one day before"):
        ForecastService(path, 1, sales).forecast_demand(target, 1)


def test_rejects_dates_inside_model_training_period(saved_model):
    path, sales, report, _, _ = saved_model
    target = report["training"]["last_label_date"]
    history = sales.loc[sales["date"] < target]
    with pytest.raises(ForecastError, match="training period"):
        ForecastService(path, 1, history).forecast_demand(target, 1)


def test_rejects_retrospective_dates_used_to_select_the_model(saved_model):
    path, sales, report, _, _ = saved_model
    target = report["splits"]["validation"]["end"]
    history = sales.loc[sales["date"] < target]
    with pytest.raises(ForecastError, match="selection period"):
        ForecastService(path, 1, history).forecast_demand(target, 1)


def test_requires_28_complete_days_and_accepts_exactly_28(saved_model):
    path, sales, _, _, _ = saved_model
    last_date = date.fromisoformat(sales["date"].max())
    history = sales.loc[sales["date"] >= (last_date - timedelta(days=27)).isoformat()]
    assert (
        ForecastService(path, 1, history)
        .forecast_demand(last_date + timedelta(days=1), 1)
        .predicted_quantity
        >= 0
    )
    with pytest.raises(ForecastError, match="28 consecutive"):
        ForecastService(path, 1, history.iloc[5:]).forecast_demand(
            last_date + timedelta(days=1), 1
        )
    with pytest.raises(ForecastError, match="missing item-days"):
        ForecastService(path, 1, history.drop(history.index[10]))


@pytest.mark.parametrize("item", [0, -1, True, "1", 999])
def test_rejects_invalid_or_unknown_item(saved_model, item):
    path, sales, _, _, _ = saved_model
    with pytest.raises(ForecastError):
        ForecastService(path, 1, sales).forecast_demand("2025-04-23", item)


def test_rejects_absent_restaurant_and_provenance_mismatch(saved_model):
    path, sales, _, _, _ = saved_model
    with pytest.raises(ForecastError, match="requested restaurant"):
        ForecastService(path, 2, sales)
    with pytest.raises(ForecastError, match="provenance"):
        ForecastService(path, 1, sales.assign(is_synthetic=False))


@pytest.mark.parametrize(
    "target", ["bad", "2025-02-30", "20250423", "2025-04-23T00:00:00", None]
)
def test_rejects_invalid_date(saved_model, target):
    path, sales, _, _, _ = saved_model
    with pytest.raises(ForecastError, match="date|format"):
        ForecastService(path, 1, sales).forecast_demand(target, 1)


def test_rejects_missing_corrupt_and_incompatible_artifacts(saved_model, tmp_path):
    _, sales, _, _, artifact = saved_model
    path = tmp_path / "model.joblib"
    with pytest.raises(ForecastError, match="Cannot load"):
        ForecastService(path, 1, sales)
    path.write_bytes(b"")
    with pytest.raises(ForecastError, match="Cannot load"):
        ForecastService(path, 1, sales)
    for field, value in [
        ("feature_version", "unknown"),
        ("features", []),
        ("runtime", {}),
        ("model_version", ""),
    ]:
        bad = {
            "pipeline": artifact["pipeline"],
            "metadata": {**artifact["metadata"], field: value},
        }
        joblib.dump(bad, path)
        with pytest.raises(ForecastError):
            ForecastService(path, 1, sales)


def test_cli_returns_forecast_and_synthetic_context(saved_model, tmp_path):
    path, sales, _, _, _ = saved_model
    source = tmp_path / "history.csv"
    sales.to_csv(source, index=False)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ml.src.inference",
            str(source),
            "--model",
            str(path),
            "--restaurant-id",
            "1",
            "--menu-item-id",
            "2",
            "--date",
            "2025-04-23",
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["forecast"]["date"] == "2025-04-23"
    assert output["context"]["is_synthetic"] is True
    assert output["context"]["restaurant_id"] == 1
