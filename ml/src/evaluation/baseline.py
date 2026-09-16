"""Evaluate the previous-week baseline with explicit chronological holdouts."""

import argparse
import hashlib
import json
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from io import BytesIO
from pathlib import Path

import pandas as pd

from ml.src.evaluation.metrics import forecast_metrics
from ml.src.training.seasonal_naive import (
    LAG_DAYS,
    MODEL_VERSION,
    previous_week_predictions,
)


def evaluate_baseline(
    sales: pd.DataFrame, validation_days: int = 56, test_days: int = 56
) -> tuple[dict, pd.DataFrame]:
    """Evaluate successive daily forecasts, assuming each earlier day is finalized.

    Keep the last test_days for testing and the preceding validation_days for
    validation. This first evaluator requires all item series to cover both
    holdouts and have seven days of history before validation begins.
    """
    if validation_days < 1 or test_days < 1:
        raise ValueError("Validation and test durations must be positive.")
    predictions = previous_week_predictions(sales)
    end = predictions["date"].max()
    test_start = end - pd.Timedelta(days=test_days - 1)
    validation_start = test_start - pd.Timedelta(days=validation_days)
    history_end = validation_start - pd.Timedelta(days=1)
    earliest_required = validation_start - pd.Timedelta(days=LAG_DAYS)
    groups = predictions.groupby(["restaurant_id", "menu_item_id"])
    for key, group in groups:
        if group["date"].min() > earliest_required or group["date"].max() != end:
            raise ValueError(
                f"Series {key} needs complete validation/test coverage and "
                f"at least {LAG_DAYS} days of prior history. "
                "Supply more data or reduce holdout durations."
            )
    scored = predictions.loc[predictions["date"] >= validation_start].copy()
    if scored["predicted_quantity"].isna().any():
        raise ValueError("Missing previous-week observations in evaluation windows.")
    scored["split"] = "validation"
    scored.loc[scored["date"] >= test_start, "split"] = "test"
    scored["forecast_origin"] = scored["date"] - pd.Timedelta(days=1)
    scored["model_version"] = MODEL_VERSION

    report = {
        "model_version": MODEL_VERSION,
        "formula": "predicted_quantity(t) = quantity_sold(t - 7 calendar days)",
        "features": ["same restaurant/item quantity_sold at t-7"],
        "parameters_fitted": False,
        "protocol": "rolling one-day-ahead; actuals available through prior day",
        "is_synthetic": bool(predictions["is_synthetic"].iloc[0]),
        "dataset_rows": len(predictions),
        "item_series": len(groups),
        "history": {
            "start": predictions["date"].min().date().isoformat(),
            "end": history_end.date().isoformat(),
        },
        "splits": {},
        "metric_notes": {
            "mae_units": "Mean absolute error per item-day, in units sold.",
            "wape_percent": "100 * sum(abs(actual - predicted)) / sum(actual); "
            "null when total actual sales is zero. Higher-volume items weigh more.",
        },
        "limitations": [
            "Synthetic data tests the pipeline, not real restaurant accuracy.",
            "This is daily rolling evaluation, not a whole holdout forecast made at once.",
            "Earlier holdout actuals are used only once they are in a target's past.",
            "Sales do not reveal unmet demand from stockouts or unavailable items.",
            "Baseline requires seven-day history; no cold-start fallback is assumed.",
            (
                "Test results are reported now for this fixed baseline; do not use them "
                "to tune later models. Tune on validation and freeze before test scoring."
            ),
        ],
        "runtime": {
            "python": platform.python_version(),
            "pandas": version("pandas"),
            "numpy": version("numpy"),
        },
    }
    for split, frame in scored.groupby("split", sort=False):
        by_item = []
        for (restaurant, item), group in frame.groupby(
            ["restaurant_id", "menu_item_id"]
        ):
            by_item.append(
                {
                    "restaurant_id": int(restaurant),
                    "menu_item_id": int(item),
                    **forecast_metrics(
                        group["quantity_sold"], group["predicted_quantity"]
                    ),
                }
            )
        report["splits"][split] = {
            "start": frame["date"].min().date().isoformat(),
            "end": frame["date"].max().date().isoformat(),
            "days": int(frame["date"].nunique()),
            **forecast_metrics(frame["quantity_sold"], frame["predicted_quantity"]),
            "by_item": by_item,
        }
    return report, scored.reset_index(drop=True)


def render_report(report: dict) -> str:
    """Render a readable report with aggregate and per-item errors."""

    def percentage(value: float | None) -> str:
        return "undefined (zero actual sales)" if value is None else f"{value:.2f}%"

    lines = [
        "# Previous-week sales baseline",
        "",
        (
            f"Model version: `{report['model_version']}`. "
            f"Synthetic dataset: **{report['is_synthetic']}**."
        ),
        "",
        (
            "For each menu item, predict tomorrow's sales using that weekday's sales "
            "from the previous week. No parameters are fitted."
        ),
        "",
        f"Initial history: {report['history']['start']} to {report['history']['end']}.",
        f"Protocol: {report['protocol']}.",
        "",
        "| Split | Dates | Item-days | MAE (units) | WAPE |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for split, metrics in report["splits"].items():
        lines.append(
            f"| {split} | {metrics['start']} to {metrics['end']} | {metrics['rows']} | "
            f"{metrics['mae_units']:.2f} | {percentage(metrics['wape_percent'])} |"
        )
    lines += [
        "",
        (
            "MAE is the average number of units a forecast misses by per menu item per "
            "day. WAPE expresses total absolute error relative to total sales volume; "
            "it is not an accuracy percentage. Zero-sales days contribute to error."
        ),
        "",
        "## Per-item results",
        "",
        "| Split | Restaurant | Menu item | MAE (units) | WAPE |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for split, metrics in report["splits"].items():
        for item in metrics["by_item"]:
            lines.append(
                f"| {split} | {item['restaurant_id']} | {item['menu_item_id']} | "
                f"{item['mae_units']:.2f} | {percentage(item['wape_percent'])} |"
            )
    lines += ["", "## Interpretation and limitations", ""]
    lines += [f"- {note}" for note in report["limitations"]]
    lines += [
        "",
        (
            "`report.json` contains full-precision metrics and runtime versions. "
            "`predictions.csv` records each target date, forecast origin, source date, "
            "actual quantity, prediction and split for inspection."
        ),
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """Write baseline metrics and predictions without altering the input CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--validation-days", type=int, default=56)
    parser.add_argument("--test-days", type=int, default=56)
    parser.add_argument("--output-dir", type=Path, default=Path("ml/reports/baseline"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    outputs = [
        args.output_dir / name
        for name in ("report.json", "report.md", "predictions.csv")
    ]
    if args.csv.resolve() in [path.resolve() for path in outputs]:
        parser.error("Output paths must differ from the source CSV.")
    if not args.overwrite and any(path.exists() for path in outputs):
        parser.error(
            "Output already exists; choose a new directory or use --overwrite."
        )
    try:
        source = args.csv.read_bytes()
        sales = pd.read_csv(BytesIO(source), dtype="string", keep_default_na=False)
        report, predictions = evaluate_baseline(
            sales, args.validation_days, args.test_days
        )
        report["source_sha256"] = hashlib.sha256(source).hexdigest()
        report["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
        args.output_dir.mkdir(parents=True, exist_ok=True)
        outputs[0].write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        outputs[1].write_text(render_report(report))
        predictions.to_csv(outputs[2], index=False, date_format="%Y-%m-%d")
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(render_report(report))
    print(f"Saved reports and predictions to {args.output_dir}.")


if __name__ == "__main__":
    main()
