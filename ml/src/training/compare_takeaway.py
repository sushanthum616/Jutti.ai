"""Compare frozen takeaway models offline on the existing eligible item-days."""

import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.src.data.analyze_takeaway import verify_delivery
from ml.src.evaluation.metrics import forecast_metrics
from ml.src.features.takeaway import (
    FEATURE_VERSION,
    FEATURES,
    KEY,
    NUMERIC,
    SPLITS,
    build_panel,
    select_items,
    validate_observed,
)
from ml.src.training.train_takeaway import coverage_report, eligible_rows, make_model

CANDIDATES = ("baseline", "ridge", "rf", "hgb")
PROTOCOL = Path(__file__).resolve().parents[3] / "docs/ml-model-comparison-protocol.md"


def choose_method(validation_metrics):
    """Use pooled MAE and preserve the protocol's tie order."""
    return min(CANDIDATES, key=lambda name: validation_metrics[name]["mae_units"])


def models():
    """Construct dense pipelines with identical feature order and train-only fitting."""
    categorical = (
        "item",
        OneHotEncoder(handle_unknown="error", sparse_output=False),
        ["menu_item_key"],
    )
    ridge_features = ColumnTransformer(
        [categorical, ("numeric", StandardScaler(), NUMERIC)]
    )
    hgb_features = ColumnTransformer([categorical, ("numeric", "passthrough", NUMERIC)])
    return {
        "ridge": Pipeline([("features", ridge_features), ("model", Ridge(alpha=1))]),
        "rf": make_model({"max_depth": 6, "min_samples_leaf": 3}),
        "hgb": Pipeline(
            [
                ("features", hgb_features),
                (
                    "model",
                    HistGradientBoostingRegressor(
                        max_iter=100,
                        learning_rate=0.1,
                        max_leaf_nodes=15,
                        l2_regularization=1,
                        random_state=42,
                        early_stopping=False,
                    ),
                ),
            ]
        ),
    }


def _metrics(rows, method):
    if rows.empty:
        return None
    return forecast_metrics(rows.quantity_observed, rows[f"{method}_prediction"])


def _prediction_frame(rows, split, fitted):
    frame = rows[KEY + ["quantity_observed"]].copy()
    frame.insert(0, "split", split)
    frame["baseline_prediction"] = np.maximum(0, rows.lag_7.to_numpy())
    for name, model in fitted.items():
        frame[f"{name}_prediction"] = (
            np.maximum(0, model.predict(rows[FEATURES])) if not rows.empty else []
        )
    return frame


def evaluate(observed, selected):
    """Fit on train, choose by validation MAE, then describe retrospective test."""
    scoped = observed.merge(selected[KEY[:2]], on=KEY[:2], validate="many_to_one")
    panel = build_panel(scoped, SPLITS["train"][0], SPLITS["test"][1])
    train = eligible_rows(panel, "train")
    validation = eligible_rows(panel, "validation")
    if (
        train.empty
        or validation.empty
        or set(train.menu_item_key) != set(selected.menu_item_key)
    ):
        raise ValueError(
            "Insufficient eligible training/validation data for selected items"
        )

    fitted = models()
    for model in fitted.values():
        model.fit(train[FEATURES], train.quantity_observed)

    validation_predictions = _prediction_frame(validation, "validation", fitted)
    validation_scores = {
        name: _metrics(validation_predictions, name) for name in CANDIDATES
    }
    winner = choose_method(validation_scores)
    test_predictions = _prediction_frame(eligible_rows(panel, "test"), "test", fitted)
    predictions = pd.concat(
        [validation_predictions, test_predictions], ignore_index=True
    )
    if predictions.duplicated(KEY).any():
        raise ValueError("Duplicate evaluation keys")

    evaluation = {}
    for split in ("validation", "test"):
        rows = predictions.loc[predictions.split == split]
        evaluation[split] = {
            "overall": {name: _metrics(rows, name) for name in CANDIDATES},
            "by_item": [
                {
                    "restaurant_key": item["restaurant_key"],
                    "menu_item_key": item["menu_item_key"],
                    "rows": len(item_rows),
                    "metrics": {name: _metrics(item_rows, name) for name in CANDIDATES},
                }
                for item in selected[KEY[:2]].to_dict("records")
                for item_rows in [
                    rows.loc[
                        rows.restaurant_key.eq(item["restaurant_key"])
                        & rows.menu_item_key.eq(item["menu_item_key"])
                    ]
                ]
            ],
        }
    report = {
        "protocol_sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        "comparison_code_sha256": hashlib.sha256(
            Path(__file__).read_bytes()
        ).hexdigest(),
        "feature_version": FEATURE_VERSION,
        "features": FEATURES,
        "splits": SPLITS,
        "candidates_in_tie_order": CANDIDATES,
        "selected_method_on_validation": winner,
        "selection_metric": "pooled_validation_mae_units",
        "selected_items": selected.to_dict("records"),
        "training_rows": len(train),
        "training_label_start": train.date.min().date().isoformat(),
        "training_label_end": train.date.max().date().isoformat(),
        "selection_cutoff": SPLITS["validation"][1],
        "refit_on_holdouts": False,
        "target": "recorded_order_quantity_on_observed_days",
        "production_ready": False,
        "evaluation": evaluation,
        "coverage": coverage_report(panel),
        "runtime": {
            "python": platform.python_version(),
            **{
                name: version(name)
                for name in ("numpy", "pandas", "scikit-learn", "joblib")
            },
        },
        "limitations": [
            "Scores condition on observed target quantities and 28 recorded prior days; missing days are not zero.",
            "Earlier observed holdout quantities supply later lags; ingestion timing is unverified.",
            "The test labels and prior test results were already examined; this retrospective test is not a fresh unbiased holdout.",
            "No per-item validation evidence exists for an item with zero validation rows, including Plain Papadum in the recorded run.",
            "This offline comparison does not promote a model or change an active artifact, API, database, or inventory action.",
        ],
    }
    return report, predictions, fitted


def run(source, output):
    """Verify input and write only a fresh local comparison directory."""
    output = Path(output)
    if output.exists():
        raise FileExistsError("Choose a new comparison output directory")
    source = verify_delivery(source)
    observed = validate_observed(pd.read_csv(source / "daily_item_sales_observed.csv"))
    _, selected = select_items(observed)
    names = pd.read_csv(source / "restaurant_products_clean.csv")[
        [*KEY[:2], "item_name"]
    ]
    selected = selected.merge(names, validate="one_to_one")
    report, predictions, fitted = evaluate(observed, selected)
    report["input_manifest_sha256"] = hashlib.sha256(
        (source / "manifest.json").read_bytes()
    ).hexdigest()
    output.mkdir(parents=True)
    (output / "evaluation.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    predictions.to_csv(output / "predictions.csv", index=False)
    for name, model in fitted.items():
        joblib.dump(model, output / f"{name}.joblib")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.source, args.output_dir)
    print(
        json.dumps(
            {"selected_method_on_validation": report["selected_method_on_validation"]},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
