"""Train the widened (top-N items per restaurant) takeaway experiment, v2.

Separate from v1: it writes its own output directory and never changes the
active-model registry. See ml/src/features/takeaway_v2.py for the active-day
zero assumption that makes the wider item set possible.
"""

import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from ml.src.data.analyze_takeaway import verify_delivery
from ml.src.evaluation.metrics import forecast_metrics
from ml.src.features.takeaway import KEY, SPLITS, validate_observed
from ml.src.features.takeaway_v2 import (
    CATEGORICAL,
    DEFAULT_TOP_N,
    FEATURE_VERSION,
    FEATURES,
    MIN_SELL_RATE,
    MIN_USABLE_TRAINING_DAYS,
    NUMERIC,
    build_active_panel,
    select_items,
)
from ml.src.training.train_takeaway import compare, coverage_report, eligible_rows

MODEL_VERSION = "takeaway-active-rf-v2"
ARTIFACT_NAME = f"{MODEL_VERSION}.joblib"
CANDIDATES = [
    {"max_depth": 6, "min_samples_leaf": 3},
    {"max_depth": 12, "min_samples_leaf": 7},
    {"max_depth": 16, "min_samples_leaf": 5},
]
LIMITATIONS = [
    "Assumes an item with no recorded line on a day the restaurant recorded any order sold zero; it may instead have been unavailable or unrecorded.",
    "Days with no restaurant records, and days before an item's first recorded sale, stay unknown and are never scored.",
    "Whether a day is active is known from that day's own records; a live forecast would need the planned opening schedule instead.",
    "Targets are recorded order quantities, not verified completed sales; the source supplies no currency or timezone.",
    "One-day-ahead forecasts: each prediction uses the previous day's quantity, so it cannot forecast several days ahead.",
    "Scores are not comparable with v1, which scored only observed non-zero item-days for three items.",
]


def make_model(config):
    return Pipeline(
        [
            (
                "features",
                ColumnTransformer(
                    [
                        (
                            "keys",
                            OneHotEncoder(handle_unknown="error", sparse_output=False),
                            CATEGORICAL,
                        ),
                        ("numeric", "passthrough", NUMERIC),
                    ]
                ),
            ),
            (
                "model",
                RandomForestRegressor(
                    n_estimators=100, random_state=42, n_jobs=1, **config
                ),
            ),
        ]
    )


def evaluate(observed, selected, fixed_config=None):
    """Only validation chooses configuration. Test data never fits or selects."""
    observed = validate_observed(observed)
    panel = build_active_panel(
        observed, selected, SPLITS["train"][0], SPLITS["test"][1]
    )
    train, val = eligible_rows(panel, "train"), eligible_rows(panel, "validation")
    if (
        train.empty
        or val.empty
        or set(train.menu_item_key) != set(selected.menu_item_key)
    ):
        raise ValueError(
            "Insufficient eligible training/validation data for selected items"
        )
    candidates = [fixed_config] if fixed_config is not None else CANDIDATES
    trials, best, best_error, chosen = [], None, float("inf"), None
    for config in candidates:
        model = make_model(config)
        model.fit(train[FEATURES], train.quantity_observed)
        metric = forecast_metrics(val.quantity_observed, model.predict(val[FEATURES]))
        trials.append({"configuration": config, "validation": metric})
        if metric["mae_units"] < best_error:
            best, best_error, chosen = model, metric["mae_units"], config
    baseline_error = forecast_metrics(val.quantity_observed, val.lag_7)["mae_units"]
    preferred = "model" if best_error < baseline_error else "baseline"
    # All choices are frozen before generating any test predictions or metrics.
    predictions = []
    for split in ("validation", "test"):
        rows = eligible_rows(panel, split)
        result = rows[KEY + ["quantity_observed"]].copy()
        result["split"] = split
        result["baseline_prediction"] = rows.lag_7.to_numpy()
        result["model_prediction"] = (
            best.predict(rows[FEATURES]) if not rows.empty else []
        )
        predictions.append(result)
    predictions = pd.concat(predictions, ignore_index=True)
    report = {
        "model_version": MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "features": FEATURES,
        "splits": SPLITS,
        "seed": 42,
        "selection_rule": {
            "period": "2018-01-01..2018-12-31",
            "top_n_per_restaurant": int(
                selected.groupby("restaurant_key").size().max()
            ),
            "min_sell_rate": MIN_SELL_RATE,
            "min_usable_training_days": MIN_USABLE_TRAINING_DAYS,
        },
        "selected_configuration": chosen,
        "validation_candidates": trials,
        "preferred_method_on_validation": preferred,
        "selected_items": selected.to_dict("records"),
        "training_rows": len(train),
        "training_label_start": train.date.min().date().isoformat(),
        "training_label_end": train.date.max().date().isoformat(),
        "selection_cutoff": SPLITS["validation"][1],
        "refit_on_holdouts": False,
        "target": "recorded_order_quantity_on_active_days_zero_filled",
        "production_ready": False,
        "completed_sales_verified": False,
        "evaluation": compare(predictions, selected),
        "coverage": coverage_report(panel),
        "runtime": {
            "python": platform.python_version(),
            **{p: version(p) for p in ("numpy", "pandas", "scikit-learn", "joblib")},
        },
        "limitations": LIMITATIONS,
    }
    return report, predictions, panel, {"pipeline": best, "metadata": report}


def _metric_cell(metric):
    if metric is None:
        return "unavailable"
    wape = metric["wape_percent"]
    wape = "n/a" if wape is None else f"{wape:.1f}%"
    return f"{metric['mae_units']:.2f} / {wape}"


def _improvement(result):
    base, model = result["baseline"], result["model"]
    if not base or not model or base["mae_units"] == 0:
        return "n/a"
    return f"{100 * (1 - model['mae_units'] / base['mae_units']):+.1f}%"


def render_readme(report, selected):
    names = selected.set_index("menu_item_key").item_name.to_dict()
    rule = report["selection_rule"]
    text = [
        "# Takeaway forecasting experiment v2 (widened item set)",
        "",
        (
            f"Model `{report['model_version']}`, features `{report['feature_version']}`. "
            "Research experiment only: not the active model, not production-ready."
        ),
        "",
        (
            "Target: recorded order quantity per item-day. On days the restaurant recorded "
            "any order, an item with no recorded line counts as zero; days without any "
            "restaurant record stay unknown and are not scored."
        ),
        "",
        (
            f"Items: top {rule['top_n_per_restaurant']} per restaurant by 2018 recorded units, "
            f"sold on at least {rule['min_sell_rate']:.0%} of 2018 active days, with at least "
            f"{rule['min_usable_training_days']} usable training days "
            f"({len(selected)} items). Validation-selected method: "
            f"**{report['preferred_method_on_validation']}**; Random Forest configuration "
            f"{report['selected_configuration']}; {report['training_rows']} training examples."
        ),
        "",
        "## Overall results",
        "",
        "Baseline: same weekday last week (`lag_7`). MAE in units per item-day.",
        "",
        "| Split | Item-days | Baseline MAE / WAPE | Model MAE / WAPE | MAE reduction vs baseline |",
        "| --- | ---: | --- | --- | ---: |",
    ]
    for split, result in report["evaluation"].items():
        text.append(
            f"| {split} | {result['rows']} | {_metric_cell(result['baseline'])} | "
            f"{_metric_cell(result['model'])} | {_improvement(result)} |"
        )
    text += [
        "",
        "## Per-item test results",
        "",
        "| Restaurant | Item | Item-days | Baseline MAE / WAPE | Model MAE / WAPE | MAE reduction vs baseline |",
        "| --- | --- | ---: | --- | --- | ---: |",
    ]
    for row in report["evaluation"]["test"]["by_item"]:
        text.append(
            f"| {row['restaurant_key']} | {names[row['menu_item_key']]} | {row['rows']} | "
            f"{_metric_cell(row['baseline'])} | {_metric_cell(row['model'])} | "
            f"{_improvement(row)} |"
        )
    sensitivity = report.get("duplicate_sensitivity")
    if sensitivity:
        test = sensitivity["evaluation"]["test"]
        text += [
            "",
            "## Duplicate sensitivity",
            "",
            (
                f"Removing {sensitivity['removed_source_lines']} excess identical source lines "
                f"(frozen configuration, refit on alternative training labels): test model "
                f"{_metric_cell(test['model'])} vs baseline {_metric_cell(test['baseline'])}."
            ),
        ]
    text += ["", "## Limitations", "", *[f"- {x}" for x in report["limitations"]]]
    return "\n".join(text) + "\n"


def run(source, output, top_n=DEFAULT_TOP_N):
    source, output = verify_delivery(source), Path(output)
    if output.exists():
        raise FileExistsError("Choose a new experiment output directory")
    observed = validate_observed(pd.read_csv(source / "daily_item_sales_observed.csv"))
    _, selected = select_items(observed, top_n)
    names = pd.read_csv(source / "restaurant_products_clean.csv")[
        KEY[:2] + ["item_name"]
    ]
    selected = selected.merge(names, on=KEY[:2], validate="one_to_one")
    report, predictions, _panel, artifact = evaluate(observed, selected)
    lines = pd.read_csv(
        source / "restaurant_orders_clean.csv",
        usecols=KEY[:2] + ["order_date", "quantity", "exact_duplicate_occurrence"],
    )
    retained = lines.loc[lines.exact_duplicate_occurrence == 1]
    alternative = (
        retained.groupby(KEY[:2] + ["order_date"], as_index=False)
        .quantity.sum()
        .rename(columns={"order_date": "date", "quantity": "quantity_observed"})
    )
    sensitivity, sensitivity_predictions, _, _ = evaluate(
        alternative, selected, report["selected_configuration"]
    )
    report["duplicate_sensitivity"] = {
        "policy": "Remove excess exact source duplicates only in this alternative; fixed items and model configuration, fit alternative training labels only.",
        "removed_source_lines": int((lines.exact_duplicate_occurrence > 1).sum()),
        "removed_source_units": int(
            lines.loc[lines.exact_duplicate_occurrence > 1, "quantity"].sum()
        ),
        "evaluation": sensitivity["evaluation"],
    }
    report["input_manifest_sha256"] = hashlib.sha256(
        (source / "manifest.json").read_bytes()
    ).hexdigest()
    output.mkdir(parents=True)
    predictions.to_csv(output / "predictions.csv", index=False)
    sensitivity_predictions.to_csv(
        output / "duplicate_sensitivity_predictions.csv", index=False
    )
    pd.DataFrame(report["coverage"]).to_csv(
        output / "evaluation_coverage.csv", index=False
    )
    selected.to_csv(output / "selected_items.csv", index=False)
    (output / "evaluation.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    joblib.dump(artifact, output / ARTIFACT_NAME)
    (output / "README.md").write_text(render_readme(report, selected))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N)
    args = parser.parse_args()
    report = run(args.source, args.output_dir, args.top_n)
    summary = {
        split: {k: result[k] for k in ("rows", "baseline", "model")}
        for split, result in report["evaluation"].items()
    }
    print(
        json.dumps(
            {
                "items": len(report["selected_items"]),
                "configuration": report["selected_configuration"],
                "evaluation": summary,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
