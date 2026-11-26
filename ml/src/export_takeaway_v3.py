"""Export v3 research results and next-week forecast for the local Forecasts page.

Reads the finished v3 experiment folder; it never refits or re-predicts.

- `series`: 1-day-ahead test predictions (source dates, Apr-Jul 2019). The test
  scores in `test` are computed on exactly these rows, so the chart and the score
  cards agree. All-horizon scores are kept in `test_all_horizons`.
- `forward`: the 7-day forecast after the last replayed day, on the demo's shifted
  display dates (default: origin Sat 2026-12-05, targets Dec 6-12).

v3 is a research model, not production-ready, and the forecast has no actuals.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from ml.src.data.analyze_takeaway import verify_delivery
from ml.src.evaluation.metrics import forecast_metrics

REPO = Path(__file__).resolve().parents[2]
MODEL_VERSION = "takeaway-horizon-rf-v3"
SERIES_HORIZON = 1
# Restaurant names the local demo loader (backend/app/seed_takeaway.py) saves, so the
# Shortages page and the agent can find each forecast's restaurant in the backend.
# ml/tests/test_takeaway_export_v3.py keeps the two in sync.
DEMO_RESTAURANT_NAMES = {
    "takeaway_r1": "Takeaway R1 (replayed 2015-2019 history)",
    "takeaway_r2": "Takeaway R2 (replayed 2015-2019 history)",
}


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


def export_summary(source, experiment, output):
    source, experiment, output = verify_delivery(source), Path(experiment), Path(output)
    report = json.loads((experiment / "evaluation.json").read_text())
    if report["model_version"] != MODEL_VERSION:
        raise ValueError(f"Expected a {MODEL_VERSION} experiment")
    digest = hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest()
    if report["input_manifest_sha256"] != digest:
        raise ValueError("Cleaned source does not belong to this experiment")
    validation = json.loads((source / "validation_report.json").read_text())
    selected = report["selected_items"]
    keys = [x["menu_item_key"] for x in selected]

    predictions = pd.read_csv(experiment / "predictions.csv")
    one_day = predictions[predictions.horizon == SERIES_HORIZON]
    test = one_day[one_day.split == "test"]
    valid = one_day[one_day.split == "validation"]
    if set(test.menu_item_key) != set(keys):
        raise ValueError("Test predictions do not cover every selected item")

    forward = pd.read_csv(experiment / "forward_forecast.csv")
    meta = report["forward_forecast"]
    if len(forward) != meta["rows"] or set(forward.menu_item_key) != set(keys):
        raise ValueError("Forward forecast does not match the experiment report")
    origin = forward.display_origin_date.unique()
    if list(origin) != [meta["display_end"]]:
        raise ValueError("Forward forecast dates do not match the report's display end")

    start, end = report["splits"]["test"]
    calendar_days = len(pd.date_range(start, end))
    coverage = []
    for x in selected:
        scored = int((test.menu_item_key == x["menu_item_key"]).sum())
        coverage.append(
            {
                "restaurant_key": x["restaurant_key"],
                "menu_item_key": x["menu_item_key"],
                "calendar_days": calendar_days,
                "scored_days": scored,
                # Days without a scored row: no recorded orders that day, or too little
                # history. Never filled with zero sales.
                "unknown_label_days": calendar_days - scored,
                "observed_label_insufficient_history_days": 0,
            }
        )

    series = test[
        [
            "restaurant_key",
            "menu_item_key",
            "date",
            "quantity_observed",
            "baseline_prediction",
            "model_prediction",
        ]
    ]
    value = {
        "dataset_kind": "supplied_takeaway_orders",
        "model_version": MODEL_VERSION,
        "production_ready": False,
        "forecast_status": "research_forecast",
        "source_manifest_sha256": digest,
        "source_rows": validation["order_rows_preserved"],
        "source_items": validation["catalog_rows_preserved"],
        "source_restaurants": len(validation["restaurants"]),
        "source_start": min(r["first_date"] for r in validation["restaurants"]),
        "source_end": max(r["last_date"] for r in validation["restaurants"]),
        "training_range": report["splits"]["train"],
        "test_range": report["splits"]["test"],
        "training_rows": report["training_rows"],
        "series_horizon_days": SERIES_HORIZON,
        "test": {
            **_metrics(test),
            "by_item": [
                {
                    "restaurant_key": x["restaurant_key"],
                    "menu_item_key": x["menu_item_key"],
                    **_metrics(test[test.menu_item_key == x["menu_item_key"]]),
                }
                for x in selected
            ],
        },
        "test_all_horizons": {
            k: report["evaluation"]["test"][k] for k in ("rows", "baseline", "model")
        },
        "coverage": coverage,
        "items": [
            {
                "restaurant_key": x["restaurant_key"],
                "menu_item_key": x["menu_item_key"],
                "name": x["item_name"],
                "validation_days": int(
                    (valid.menu_item_key == x["menu_item_key"]).sum()
                ),
            }
            for x in selected
        ],
        "series": json.loads(series.to_json(orient="records")),
        "forward": {
            "origin_date": meta["display_end"],
            "restaurants": [
                {"restaurant_key": k, "name": DEMO_RESTAURANT_NAMES[k]}
                for k in sorted({x["restaurant_key"] for x in selected})
            ],
            "source_origin_date": meta["origin_date"],
            "dates_shifted": True,
            "rows": [
                {
                    "restaurant_key": r.restaurant_key,
                    "menu_item_key": r.menu_item_key,
                    "date": r.display_date,
                    "weekday": r.target_weekday,
                    "horizon": int(r.horizon),
                    "baseline_prediction": float(r.baseline_prediction),
                    "model_prediction": float(r.model_prediction),
                }
                for r in forward.itertuples(index=False)
            ],
        },
        "limitations": report["limitations"],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(output)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source",
        type=Path,
        default=REPO / "ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset",
    )
    parser.add_argument(
        "--experiment", type=Path, default=REPO / "ml/reports/takeaway-experiment-v3"
    )
    parser.add_argument(
        "--output", type=Path, default=REPO / "frontend/public/takeaway/summary.json"
    )
    args = parser.parse_args()
    result = export_summary(args.source, args.experiment, args.output)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "model": result["model_version"],
                "items": len(result["items"]),
                "forecast_dates": [
                    result["forward"]["rows"][0]["date"],
                    result["forward"]["rows"][-1]["date"],
                ],
            }
        )
    )


if __name__ == "__main__":
    main()
