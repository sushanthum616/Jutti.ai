"""Train the 1-7 day ahead takeaway experiment (v3) and forecast the next week.

Uses the v2 item selection and active-day zero assumption, with features built
at the forecast origin (see ml/src/features/takeaway_horizon.py). Rows belong to
a split by their target date. Writes its own output directory and never changes
the active-model registry.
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
from ml.src.demo_sales_report import DEFAULT_DISPLAY_END, week_offset
from ml.src.evaluation.metrics import forecast_metrics
from ml.src.features.takeaway import KEY, SPLITS, validate_observed
from ml.src.features.takeaway_horizon import (
    BASELINE,
    CATEGORICAL,
    FEATURE_VERSION,
    FEATURES,
    HORIZONS,
    NUMERIC,
    ROW_KEY,
    build_horizon_panel,
)
from ml.src.features.takeaway_v2 import DEFAULT_TOP_N, select_items

MODEL_VERSION = "takeaway-horizon-rf-v3"
ARTIFACT_NAME = f"{MODEL_VERSION}.joblib"
CANDIDATES = [
    {"max_depth": 6, "min_samples_leaf": 3},
    {"max_depth": 12, "min_samples_leaf": 7},
    {"max_depth": 16, "min_samples_leaf": 5},
]
SATURDAY = 5
LIMITATIONS = [
    "Uses v2's assumption that an item with no recorded line on a day the restaurant recorded any order sold zero.",
    "Assumes every target day is an opening day; only targets on which the restaurant recorded orders are scored.",
    "Targets are recorded order quantities, not verified completed sales; the source supplies no currency or timezone.",
    "The model is fitted on 2017-2018 targets only and is not refitted on 2019 data, including for the forward forecast.",
    "The forward forecast covers dates after the source ends, so it has no actual values to check against.",
    "Scores are not comparable with v1 or v2, which forecast one day ahead using the previous day's quantity.",
]


def make_model(config, n_jobs=-1):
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
                    n_estimators=100, random_state=42, n_jobs=n_jobs, **config
                ),
            ),
        ]
    )


def fit(config, rows):
    """Fit in parallel (deterministic per tree), then predict single-threaded.

    Parallel prediction sums trees in thread order, which changes the last
    floating-point bits between runs.
    """
    model = make_model(config)
    model.fit(rows[FEATURES], rows.quantity_observed)
    model.named_steps["model"].set_params(n_jobs=1)
    return model


def split_rows(panel, split):
    start, end = SPLITS[split]
    return panel.loc[
        panel.date.between(start, end) & panel.eligible_history & panel.label_observed
    ].copy()


def _metrics(rows):
    if rows.empty:
        return {"rows": 0, "baseline": None, "model": None}
    return {
        "rows": len(rows),
        **{
            name: forecast_metrics(rows.quantity_observed, rows[f"{name}_prediction"])
            for name in ("baseline", "model")
        },
    }


def weekly_totals(rows):
    """Per item and origin, totals over all seven horizons; complete weeks only."""
    complete = rows.groupby(ROW_KEY[:3]).horizon.transform("nunique").eq(len(HORIZONS))
    return (
        rows.loc[complete]
        .groupby(ROW_KEY[:3], as_index=False)[
            ["quantity_observed", "baseline_prediction", "model_prediction"]
        ]
        .sum()
    )


def compare(predictions, selected):
    reports = {}
    for split in ("validation", "test"):
        group = predictions.loc[predictions.split == split]
        reports[split] = {
            **_metrics(group),
            "by_horizon": [
                {"horizon": h, **_metrics(group.loc[group.horizon == h])}
                for h in HORIZONS
            ],
            "saturday_targets_by_horizon": [
                {
                    "horizon": h,
                    **_metrics(
                        group.loc[
                            (group.horizon == h) & (group.date.dt.dayofweek == SATURDAY)
                        ]
                    ),
                }
                for h in HORIZONS
            ],
            "weekly_totals": _metrics(weekly_totals(group)),
            "by_item": [
                {
                    **item,
                    **_metrics(group.loc[group.menu_item_key == item["menu_item_key"]]),
                }
                for item in selected[KEY[:2]].to_dict("records")
            ],
        }
    return reports


def evaluate(observed, selected, fixed_config=None):
    """Only validation chooses configuration. Test data never fits or selects."""
    observed = validate_observed(observed)
    day = pd.Timedelta(days=1)
    panel = build_horizon_panel(
        observed,
        selected,
        pd.Timestamp(SPLITS["train"][0]) - max(HORIZONS) * day,
        pd.Timestamp(SPLITS["test"][1]) - min(HORIZONS) * day,
    )
    train, val = split_rows(panel, "train"), split_rows(panel, "validation")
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
        model = fit(config, train)
        metric = forecast_metrics(val.quantity_observed, model.predict(val[FEATURES]))
        trials.append({"configuration": config, "validation": metric})
        if metric["mae_units"] < best_error:
            best, best_error, chosen = model, metric["mae_units"], config
    baseline_error = forecast_metrics(val.quantity_observed, val[BASELINE])["mae_units"]
    preferred = "model" if best_error < baseline_error else "baseline"
    # All choices are frozen before generating any test predictions or metrics.
    predictions = []
    for split in ("validation", "test"):
        rows = split_rows(panel, split)
        result = rows[ROW_KEY + ["date", "quantity_observed"]].copy()
        result["split"] = split
        result["baseline_prediction"] = rows[BASELINE].to_numpy()
        result["model_prediction"] = (
            best.predict(rows[FEATURES]) if not rows.empty else []
        )
        predictions.append(result)
    predictions = pd.concat(predictions, ignore_index=True)
    report = {
        "model_version": MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "features": FEATURES,
        "baseline": BASELINE,
        "horizons": list(HORIZONS),
        "splits": SPLITS,
        "split_assignment": "target_date",
        "seed": 42,
        "selected_configuration": chosen,
        "validation_candidates": trials,
        "preferred_method_on_validation": preferred,
        "selected_items": selected.to_dict("records"),
        "training_rows": len(train),
        "training_target_start": train.date.min().date().isoformat(),
        "training_target_end": train.date.max().date().isoformat(),
        "refit_on_holdouts": False,
        "target": "recorded_order_quantity_on_active_days_zero_filled",
        "production_ready": False,
        "completed_sales_verified": False,
        "evaluation": compare(predictions, selected),
        "runtime": {
            "python": platform.python_version(),
            **{p: version(p) for p in ("numpy", "pandas", "scikit-learn", "joblib")},
        },
        "limitations": LIMITATIONS,
    }
    return report, predictions, {"pipeline": best, "metadata": report}


def forward_forecast(observed, selected, pipeline, display_end=None):
    """Forecast h = 1..7 from the last recorded day. Targets have no actuals."""
    observed = validate_observed(observed)
    origin = observed.date.max()
    rows = build_horizon_panel(observed, selected, origin, origin)
    blocked = rows.loc[~rows.eligible_history, "menu_item_key"].unique()
    if len(blocked):
        raise ValueError(f"Incomplete 28-day history at the origin for {list(blocked)}")
    result = rows[ROW_KEY + ["date"]].copy()
    result["target_weekday"] = result.date.dt.day_name()
    result["baseline_prediction"] = rows[BASELINE].to_numpy()
    result["model_prediction"] = pipeline.predict(rows[FEATURES]).round(2)
    result = result.merge(
        selected[KEY[:2] + ["item_name"]], on=KEY[:2], validate="many_to_one"
    )
    if display_end is not None:
        shift = pd.Timedelta(days=week_offset(origin, display_end))
        result.insert(0, "display_date", (result.date + shift).dt.date)
        result["display_origin_date"] = (result.origin_date + shift).dt.date
    return result


def _cell(metric):
    if metric is None:
        return "unavailable"
    wape = metric["wape_percent"]
    return f"{metric['mae_units']:.2f} / {'n/a' if wape is None else f'{wape:.1f}%'}"


def _reduction(result):
    base, model = result["baseline"], result["model"]
    if not base or not model or base["mae_units"] == 0:
        return "n/a"
    return f"{100 * (1 - model['mae_units'] / base['mae_units']):+.1f}%"


def render_readme(report, forecast):
    test = report["evaluation"]["test"]
    names = {x["menu_item_key"]: x["item_name"] for x in report["selected_items"]}
    text = [
        "# Takeaway forecasting experiment v3 (1-7 days ahead)",
        "",
        (
            f"Model `{report['model_version']}`, features `{report['feature_version']}`. "
            "Research experiment only: not the active model, not production-ready."
        ),
        "",
        (
            "Each forecast is made on an origin day using only sales up to that day, "
            "for each of the next 7 days. Baseline: the same weekday one week before "
            "the target. Rows belong to a split by target date. "
            f"{len(report['selected_items'])} items (v2 selection); Random Forest "
            f"configuration {report['selected_configuration']}; "
            f"{report['training_rows']} training rows."
        ),
        "",
        "## Results by split (all horizons)",
        "",
        "| Split | Rows | Baseline MAE / WAPE | Model MAE / WAPE | MAE reduction vs baseline |",
        "| --- | ---: | --- | --- | ---: |",
    ]
    for split, result in report["evaluation"].items():
        text.append(
            f"| {split} | {result['rows']} | {_cell(result['baseline'])} | "
            f"{_cell(result['model'])} | {_reduction(result)} |"
        )
    text += [
        "",
        "## Test results by horizon",
        "",
        "| Days ahead | Rows | Baseline MAE / WAPE | Model MAE / WAPE | MAE reduction | Saturday targets: model MAE (reduction) |",
        "| ---: | ---: | --- | --- | ---: | --- |",
    ]
    for row, sat in zip(test["by_horizon"], test["saturday_targets_by_horizon"]):
        saturday = (
            f"{sat['model']['mae_units']:.2f} ({_reduction(sat)})"
            if sat["model"]
            else "n/a"
        )
        text.append(
            f"| {row['horizon']} | {row['rows']} | {_cell(row['baseline'])} | "
            f"{_cell(row['model'])} | {_reduction(row)} | {saturday} |"
        )
    weekly = test["weekly_totals"]
    text += [
        "",
        "## Test 7-day totals per item",
        "",
        (
            f"For {weekly['rows']} item-weeks (every origin with all 7 targets scored), "
            f"total-units error: model {_cell(weekly['model'])}, baseline "
            f"{_cell(weekly['baseline'])} ({_reduction(weekly)} MAE reduction)."
        ),
        "",
        "## Per-item test results (all horizons)",
        "",
        "| Restaurant | Item | Rows | Baseline MAE / WAPE | Model MAE / WAPE | MAE reduction |",
        "| --- | --- | ---: | --- | --- | ---: |",
    ]
    for row in test["by_item"]:
        text.append(
            f"| {row['restaurant_key']} | {names[row['menu_item_key']]} | {row['rows']} | "
            f"{_cell(row['baseline'])} | {_cell(row['model'])} | {_reduction(row)} |"
        )
    date_col = "display_date" if "display_date" in forecast else "date"
    origin = forecast.iloc[0]
    origin_label = origin.get("display_origin_date", origin.origin_date)
    saturday = forecast.loc[forecast.target_weekday == "Saturday"]
    text += [
        "",
        "## Forward forecast: next Saturday",
        "",
        (
            f"Forecast made on {origin_label} for the next 7 days "
            "(`forward_forecast.csv`). These dates are after the source data ends, so "
            "there are no actual values. Display dates are replayed history, shifted "
            "by whole weeks; see the demo sales report."
        ),
        "",
        "| Restaurant | Item | Target date | Days ahead | Model forecast | Same weekday last week |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    for row in saturday.sort_values(
        ["restaurant_key", "model_prediction"], ascending=[True, False]
    ).itertuples():
        text.append(
            f"| {row.restaurant_key} | {row.item_name} | {getattr(row, date_col)} | "
            f"{row.horizon} | {row.model_prediction:.1f} | {row.baseline_prediction:.0f} |"
        )
    text += ["", "## Limitations", "", *[f"- {x}" for x in report["limitations"]]]
    return "\n".join(text) + "\n"


def run(source, output, top_n=DEFAULT_TOP_N, display_end=DEFAULT_DISPLAY_END):
    source, output = verify_delivery(source), Path(output)
    if output.exists():
        raise FileExistsError("Choose a new experiment output directory")
    observed = validate_observed(pd.read_csv(source / "daily_item_sales_observed.csv"))
    _, selected = select_items(observed, top_n)
    names = pd.read_csv(source / "restaurant_products_clean.csv")[
        KEY[:2] + ["item_name"]
    ]
    selected = selected.merge(names, on=KEY[:2], validate="one_to_one")
    report, predictions, artifact = evaluate(observed, selected)
    forecast = forward_forecast(observed, selected, artifact["pipeline"], display_end)
    report["forward_forecast"] = {
        "origin_date": forecast.origin_date.iloc[0].date().isoformat(),
        "display_end": display_end,
        "rows": len(forecast),
        "actuals_available": False,
    }
    report["input_manifest_sha256"] = hashlib.sha256(
        (source / "manifest.json").read_bytes()
    ).hexdigest()
    output.mkdir(parents=True)
    predictions.to_csv(output / "predictions.csv", index=False)
    forecast.to_csv(output / "forward_forecast.csv", index=False)
    selected.to_csv(output / "selected_items.csv", index=False)
    (output / "evaluation.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    joblib.dump(artifact, output / ARTIFACT_NAME)
    (output / "README.md").write_text(render_readme(report, forecast))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N)
    parser.add_argument("--display-end", default=DEFAULT_DISPLAY_END)
    args = parser.parse_args()
    report = run(args.source, args.output_dir, args.top_n, args.display_end)
    test = report["evaluation"]["test"]
    print(
        json.dumps(
            {
                "items": len(report["selected_items"]),
                "configuration": report["selected_configuration"],
                "test_mae": {
                    "baseline": test["baseline"]["mae_units"],
                    "model": test["model"]["mae_units"],
                },
                "test_mae_by_horizon": {
                    row["horizon"]: [
                        round(row["baseline"]["mae_units"], 3),
                        round(row["model"]["mae_units"], 3),
                    ]
                    for row in test["by_horizon"]
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
