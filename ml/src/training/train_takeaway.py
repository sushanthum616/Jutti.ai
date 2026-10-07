"""Train an isolated, coverage-limited recorded-order experiment."""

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

MODEL_VERSION = "takeaway-observed-rf-v1"
CANDIDATES = [
    {"max_depth": 6, "min_samples_leaf": 3},
    {"max_depth": 12, "min_samples_leaf": 7},
]


def make_model(config):
    return Pipeline(
        [
            (
                "features",
                ColumnTransformer(
                    [
                        (
                            "item",
                            OneHotEncoder(handle_unknown="error", sparse_output=False),
                            ["menu_item_key"],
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


def eligible_rows(panel, split):
    start, end = SPLITS[split]
    return panel.loc[
        panel.date.between(start, end) & panel.eligible_history & panel.label_observed
    ].copy()


def coverage_report(panel):
    rows = []
    for split, (start, end) in SPLITS.items():
        for (restaurant, item), group in panel.loc[
            panel.date.between(start, end)
        ].groupby(KEY[:2]):
            scored = group.eligible_history & group.label_observed
            rows.append(
                {
                    "split": split,
                    "restaurant_key": restaurant,
                    "menu_item_key": item,
                    "calendar_days": len(group),
                    "observed_label_days": int(group.label_observed.sum()),
                    "eligible_history_days": int(group.eligible_history.sum()),
                    "scored_days": int(scored.sum()),
                    "unknown_label_days": int((~group.label_observed).sum()),
                    "observed_label_insufficient_history_days": int(
                        (group.label_observed & ~group.eligible_history).sum()
                    ),
                    "scored_calendar_percent": float(100 * scored.mean()),
                }
            )
    return rows


def compare(predictions, selected):
    reports = {}
    for split in ("validation", "test"):
        group = predictions.loc[predictions.split == split]

        def metrics(rows):
            if rows.empty:
                return {"rows": 0, "baseline": None, "model": None}
            return {
                "rows": len(rows),
                **{
                    name: forecast_metrics(
                        rows.quantity_observed, rows[f"{name}_prediction"]
                    )
                    for name in ("baseline", "model")
                },
            }

        reports[split] = metrics(group)
        reports[split]["by_item"] = [
            {**item, **metrics(group.loc[group.menu_item_key == item["menu_item_key"]])}
            for item in selected[["restaurant_key", "menu_item_key"]].to_dict("records")
        ]
    return reports


def evaluate(observed, selected, fixed_config=None):
    """Only validation chooses configuration. Test data never fits or selects."""
    scoped = observed.merge(selected[KEY[:2]], on=KEY[:2], validate="many_to_one")
    panel = build_panel(scoped, SPLITS["train"][0], SPLITS["test"][1])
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
        "selected_configuration": chosen,
        "validation_candidates": trials,
        "preferred_method_on_validation": preferred,
        "selected_items": selected.to_dict("records"),
        "training_rows": len(train),
        "training_label_start": train.date.min().date().isoformat(),
        "training_label_end": train.date.max().date().isoformat(),
        "selection_cutoff": SPLITS["validation"][1],
        "refit_on_holdouts": False,
        "target": "recorded_order_quantity_on_observed_days",
        "production_ready": False,
        "completed_sales_verified": False,
        "evaluation": compare(predictions, selected),
        "coverage": coverage_report(panel),
        "runtime": {
            "python": platform.python_version(),
            **{p: version(p) for p in ("numpy", "pandas", "scikit-learn", "joblib")},
        },
        "limitations": [
            "Scores condition on observed target quantities and 28 recorded prior days; missing days are not zero and selection bias remains.",
            "Observed prior quantities are not proof of complete sales coverage, availability or finalized order status.",
            "Rolling one-day evaluation assumes earlier holdout records are available before the next day; ingestion timing is unverified.",
            "No current-date readiness, recipe/stock mapping, inventory action, HTTP endpoint or development database change is implied.",
        ],
    }
    return report, predictions, panel, {"pipeline": best, "metadata": report}


def run(source, output):
    source, output = verify_delivery(source), Path(output)
    if output.exists():
        raise FileExistsError("Choose a new experiment output directory")
    observed = validate_observed(pd.read_csv(source / "daily_item_sales_observed.csv"))
    _, selected = select_items(observed)
    names = pd.read_csv(source / "restaurant_products_clean.csv")[
        KEY[:2] + ["item_name"]
    ]
    selected = selected.merge(names, validate="one_to_one")
    report, predictions, panel, artifact = evaluate(observed, selected)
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
        validate_observed(alternative), selected, report["selected_configuration"]
    )
    if not predictions[KEY + ["split"]].equals(
        sensitivity_predictions[KEY + ["split"]]
    ):
        raise ValueError("Duplicate sensitivity must use identical evaluation keys")
    report["duplicate_sensitivity"] = {
        "policy": "Remove excess exact source duplicates only in this alternative; fixed primary items and model configuration, fit alternative training labels only.",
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
    panel.to_csv(output / "calendar_panel.csv", index=False)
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
    joblib.dump(artifact, output / "takeaway-observed-rf-v1.joblib")
    text = [
        "# Takeaway historical forecasting results",
        "",
        "Target: recorded order quantities on observed item-days. No missing labels are filled with zero. These results do not estimate accuracy across all days or prove completed-sales accuracy.",
        "",
        f"Validation-selected method: **{report['preferred_method_on_validation']}**. Random forest configuration: {report['selected_configuration']}. Training examples: {report['training_rows']}.",
        "",
        "| Split | Method | Scored item-days | MAE (units) | WAPE (%) |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for split, result in report["evaluation"].items():
        for method in ("baseline", "model"):
            m = result[method]
            if m is not None:
                text.append(
                    f"| {split} | {method} | {m['rows']} | {m['mae_units']:.3f} | {m['wape_percent']:.2f} |"
                )
    text += [
        "",
        "## Per-item results",
        "",
        "| Split | Item | Days | Baseline MAE / WAPE | Model MAE / WAPE |",
        "| --- | --- | ---: | --- | --- |",
    ]
    name_map = selected.set_index("menu_item_key").item_name.to_dict()
    for split, result in report["evaluation"].items():
        for row in result["by_item"]:
            values = [
                "unavailable"
                if row[m] is None
                else f"{row[m]['mae_units']:.3f} / {row[m]['wape_percent']:.2f}%"
                for m in ("baseline", "model")
            ]
            text.append(
                f"| {split} | {name_map[row['menu_item_key']]} | {row['rows']} | {values[0]} | {values[1]} |"
            )
    text += [
        "",
        "## Evaluation coverage",
        "",
        "| Split | Item | Scored / calendar days | Unknown labels | Observed labels without sufficient history |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for row in report["coverage"]:
        text.append(
            f"| {row['split']} | {name_map[row['menu_item_key']]} | {row['scored_days']} / {row['calendar_days']} | {row['unknown_label_days']} | {row['observed_label_insufficient_history_days']} |"
        )
    text += [
        "",
        "## Duplicate sensitivity",
        "",
        "The primary data retains every line. The alternative removes excess identical lines and refits only on alternative training labels using the frozen primary configuration. See evaluation.json and duplicate_sensitivity_predictions.csv. No sensitivity outcome selects the primary model.",
        "",
        *[f"- {x}" for x in report["limitations"]],
    ]
    (output / "README.md").write_text("\n".join(text) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.source, args.output_dir)
    print(
        json.dumps(
            {
                "selected": report["selected_items"],
                "configuration": report["selected_configuration"],
                "evaluation": report["evaluation"],
                "coverage": report["coverage"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
