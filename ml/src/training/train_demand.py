"""Train a small random-forest experiment and compare against the weekly baseline."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from importlib.metadata import version
from io import BytesIO
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from ml.src.data.daily_sales import KEY
from ml.src.evaluation.baseline import evaluate_baseline
from ml.src.evaluation.metrics import forecast_metrics
from ml.src.features.demand import (
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    FEATURE_VERSION,
    LOOKBACK_DAYS,
    NUMERIC_FEATURES,
    build_features,
)

MODEL_VERSION = "demand-random-forest-v1"
RANDOM_SEED = 42
MIN_TRAIN_ROWS_PER_SERIES = 28
# Fixed before running this experiment; selection uses validation MAE only.
CANDIDATES = (
    {"name": "depth6-leaf3", "max_depth": 6, "min_samples_leaf": 3},
    {"name": "depth12-leaf7", "max_depth": 12, "min_samples_leaf": 7},
)


def make_pipeline(candidate: dict) -> Pipeline:
    """Encode IDs/weekdays categorically and fit a reproducible nonnegative regressor."""
    encoder = ColumnTransformer(
        [
            (
                "categories",
                OneHotEncoder(sparse_output=False, handle_unknown="error"),
                CATEGORICAL_FEATURES,
            ),
            ("history", "passthrough", NUMERIC_FEATURES),
        ]
    )
    return Pipeline(
        [
            ("features", encoder),
            (
                "model",
                RandomForestRegressor(
                    n_estimators=100,
                    max_depth=candidate["max_depth"],
                    min_samples_leaf=candidate["min_samples_leaf"],
                    random_state=RANDOM_SEED,
                    n_jobs=1,
                ),
            ),
        ]
    )


def train_and_evaluate(
    sales: pd.DataFrame, validation_days: int = 56, test_days: int = 56
) -> tuple[dict, pd.DataFrame, dict]:
    """Fit on history, select using validation MAE, then score a frozen model.

    No refit on validation or test is performed. Holdout features may use actuals
    from earlier holdout days, matching the baseline's rolling daily protocol.
    """
    baseline_report, baseline_predictions = evaluate_baseline(
        sales, validation_days, test_days
    )
    frame = build_features(sales)
    validation_start = pd.Timestamp(baseline_report["splits"]["validation"]["start"])
    test_start = pd.Timestamp(baseline_report["splits"]["test"]["start"])
    historical = frame.loc[frame["date"] < validation_start]
    train = historical.dropna(subset=FEATURE_COLUMNS)
    for key, group in historical.groupby(["restaurant_id", "menu_item_id"]):
        usable = group.dropna(subset=FEATURE_COLUMNS)
        if len(usable) < MIN_TRAIN_ROWS_PER_SERIES:
            raise ValueError(
                f"Series {key} needs {MIN_TRAIN_ROWS_PER_SERIES} usable training days "
                f"after {LOOKBACK_DAYS} days of feature history; reduce holdouts or add data."
            )
    heldout = frame.loc[frame["date"] >= validation_start].copy()
    if heldout[FEATURE_COLUMNS].isna().any().any():
        raise ValueError(
            "Holdout features have missing history; rows cannot be dropped."
        )
    validation = heldout.loc[heldout["date"] < test_start]

    candidates = []
    best_model = None
    best_mae = float("inf")
    selected = None
    for config in CANDIDATES:
        model = make_pipeline(config)
        model.fit(train[FEATURE_COLUMNS], train["quantity_sold"])
        metrics = forecast_metrics(
            validation["quantity_sold"], model.predict(validation[FEATURE_COLUMNS])
        )
        candidates.append({"configuration": config.copy(), "validation": metrics})
        if metrics["mae_units"] < best_mae:
            best_mae = metrics["mae_units"]
            best_model = model
            selected = config.copy()

    # Selection is now frozen. Predict both holdouts with the same trained pipeline.
    heldout["model_prediction"] = best_model.predict(heldout[FEATURE_COLUMNS])
    predictions = baseline_predictions.rename(
        columns={
            "predicted_quantity": "baseline_prediction",
            "model_version": "baseline_version",
        }
    ).merge(heldout[KEY + ["model_prediction"]], on=KEY, validate="one_to_one")
    if len(predictions) != len(baseline_predictions):
        raise ValueError("Model and baseline must score identical item-days.")
    predictions["model_version"] = MODEL_VERSION
    report = {
        "model_version": MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "features": FEATURE_COLUMNS.copy(),
        "random_seed": RANDOM_SEED,
        "n_estimators": 100,
        "selected_configuration": selected,
        "selection_rule": "Lowest validation MAE; first configuration wins ties. No test-based tuning.",
        "validation_candidates": candidates,
        "protocol": baseline_report["protocol"],
        "is_synthetic": baseline_report["is_synthetic"],
        "training": {
            "source_history": baseline_report["history"],
            "first_label_date": train["date"].min().date().isoformat(),
            "last_label_date": train["date"].max().date().isoformat(),
            "rows": len(train),
            "warmup_rows_excluded": len(historical) - len(train),
            "refit_on_validation": False,
        },
        "splits": {},
        "runtime": {
            **baseline_report["runtime"],
            "scikit-learn": version("scikit-learn"),
            "joblib": version("joblib"),
        },
        "limitations": [
            "Synthetic results demonstrate the workflow, not real restaurant accuracy.",
            "Daily rolling forecasts assume actual sales through yesterday are finalized.",
            "All rolling/lag features use historical sales; no current-day label is an input.",
            "Unknown restaurant/menu categories and fewer than 28 history days are unsupported.",
            "Predictions are unrounded expected quantities, not purchase quantities or confidence intervals.",
            "Sales may understate unmet demand during stockouts; no stock-availability data is present.",
            "No production API, automatic retraining or deployment is included.",
        ],
    }
    for split, group in predictions.groupby("split", sort=False):
        baseline = forecast_metrics(
            group["quantity_sold"], group["baseline_prediction"]
        )
        learned = forecast_metrics(group["quantity_sold"], group["model_prediction"])
        reduction = (
            100 * (baseline["mae_units"] - learned["mae_units"]) / baseline["mae_units"]
            if baseline["mae_units"] > 0
            else None
        )
        by_item = []
        for (restaurant, item), item_rows in group.groupby(
            ["restaurant_id", "menu_item_id"]
        ):
            by_item.append(
                {
                    "restaurant_id": int(restaurant),
                    "menu_item_id": int(item),
                    "baseline": forecast_metrics(
                        item_rows["quantity_sold"], item_rows["baseline_prediction"]
                    ),
                    "model": forecast_metrics(
                        item_rows["quantity_sold"], item_rows["model_prediction"]
                    ),
                }
            )
        report["splits"][split] = {
            "start": group["date"].min().date().isoformat(),
            "end": group["date"].max().date().isoformat(),
            "baseline": baseline,
            "model": learned,
            "mae_reduction_percent": reduction,
            "by_item": by_item,
        }
    report["beats_baseline_on_validation"] = (
        best_mae < report["splits"]["validation"]["baseline"]["mae_units"]
    )
    artifact = {"pipeline": best_model, "metadata": report}
    return report, predictions, artifact


def render_comparison(report: dict) -> str:
    """Explain pooled and per-item comparison results without accuracy claims."""
    lines = [
        "# First forecasting model",
        "",
        f"Model: `{report['model_version']}`. Synthetic data: **{report['is_synthetic']}**.",
        f"Selected configuration: `{report['selected_configuration']['name']}` using validation MAE.",
        f"Training labels: {report['training']['first_label_date']} to {report['training']['last_label_date']} ({report['training']['rows']} rows).",
        "",
        "| Split | Method | MAE (units/item-day) | WAPE |",
        "| --- | --- | ---: | ---: |",
    ]
    for split, metrics in report["splits"].items():
        for method in ("baseline", "model"):
            values = metrics[method]
            wape = (
                "undefined"
                if values["wape_percent"] is None
                else f"{values['wape_percent']:.2f}%"
            )
            lines.append(f"| {split} | {method} | {values['mae_units']:.2f} | {wape} |")
    lines += [
        "",
        "MAE is average absolute error in units. WAPE is an error percentage, not accuracy.",
        "",
        "## Per-item MAE",
        "",
        "| Split | Restaurant | Item | Baseline | Model |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for split, metrics in report["splits"].items():
        for item in metrics["by_item"]:
            lines.append(
                f"| {split} | {item['restaurant_id']} | {item['menu_item_id']} | {item['baseline']['mae_units']:.2f} | {item['model']['mae_units']:.2f} |"
            )
    lines += [
        "",
        "## Interpretation",
        "",
        f"Beats baseline on validation: **{report['beats_baseline_on_validation']}**.",
        "",
    ]
    lines += [f"- {note}" for note in report["limitations"]]
    lines += [
        "",
        "The selected model is frozen before test scoring. No refit on validation/test occurs. Full metrics, candidate settings and data provenance are in `report.json`.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """Run the experiment and save reports plus a versioned local model artifact."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--validation-days", type=int, default=56)
    parser.add_argument("--test-days", type=int, default=56)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("ml/reports/first-model")
    )
    parser.add_argument(
        "--model-path", type=Path, default=Path(f"ml/models/{MODEL_VERSION}.joblib")
    )
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    outputs = [
        args.output_dir / name
        for name in ("report.json", "report.md", "predictions.csv")
    ]
    paths = [path.resolve() for path in [*outputs, args.model_path]]
    if len(set(paths)) != len(paths) or args.csv.resolve() in paths:
        parser.error("Source, report and model paths must be distinct.")
    if not args.overwrite and any(path.exists() for path in paths):
        parser.error("Output exists; choose new paths or use --overwrite.")
    try:
        source = args.csv.read_bytes()
        sales = pd.read_csv(BytesIO(source), dtype="string", keep_default_na=False)
        report, predictions, artifact = train_and_evaluate(
            sales, args.validation_days, args.test_days
        )
        report["source_sha256"] = hashlib.sha256(source).hexdigest()
        report["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
        args.model_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact, args.model_path)
        # Reload our own artifact and verify inference parity before reporting success.
        restored = joblib.load(args.model_path)
        check = build_features(sales).dropna(subset=FEATURE_COLUMNS).tail(10)
        np.testing.assert_allclose(
            restored["pipeline"].predict(check[FEATURE_COLUMNS]),
            artifact["pipeline"].predict(check[FEATURE_COLUMNS]),
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        outputs[0].write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        outputs[1].write_text(render_comparison(report))
        predictions.to_csv(outputs[2], index=False, date_format="%Y-%m-%d")
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(render_comparison(report))
    print(f"Saved verified model to {args.model_path}; reports to {args.output_dir}.")


if __name__ == "__main__":
    main()
