"""Export verified takeaway results for the local frontend, without demo fallback."""

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd

from ml.src.active_model import active_model_path
from ml.src.data.analyze_takeaway import verify_delivery
from ml.src.features.takeaway import FEATURES, build_panel

REPO = Path(__file__).resolve().parents[2]


def export_summary(source, experiment, output, registry=None):
    source, experiment, output = verify_delivery(source), Path(experiment), Path(output)
    path = active_model_path() if registry is None else active_model_path(registry)
    artifact = joblib.load(path)  # Only the trusted, checksum-bound local artifact.
    report = json.loads((experiment / "evaluation.json").read_text())
    if report != json.loads(json.dumps(artifact["metadata"])):
        raise ValueError("Evaluation report does not belong to the active model")
    digest = hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest()
    if report["input_manifest_sha256"] != digest:
        raise ValueError("Cleaned source does not belong to the active model")
    validation = json.loads((source / "validation_report.json").read_text())
    coverage = [c for c in report["coverage"] if c["split"] == "test"]
    observed = pd.read_csv(source / "daily_item_sales_observed.csv")
    selected = report["selected_items"]
    observed = observed.merge(
        pd.DataFrame(selected)[["restaurant_key", "menu_item_key"]],
        validate="many_to_one",
    )
    start, end = report["splits"]["test"]
    panel = build_panel(observed, start, end)
    test = panel[
        ["restaurant_key", "menu_item_key", "date", "quantity_observed"]
    ].copy()
    test["date"] = test.date.dt.strftime("%Y-%m-%d")
    eligible = panel.eligible_history & panel.label_observed
    test["baseline_prediction"] = panel.lag_7.where(eligible)
    test["model_prediction"] = float("nan")
    if eligible.any():
        test.loc[eligible, "model_prediction"] = artifact["pipeline"].predict(
            panel.loc[eligible, FEATURES]
        )
    value = {
        "dataset_kind": "supplied_takeaway_orders",
        "model_version": report["model_version"],
        "production_ready": False,
        "forecast_status": "historical_evaluation_only",
        "source_manifest_sha256": digest,
        "source_rows": validation["order_rows_preserved"],
        "source_items": validation["catalog_rows_preserved"],
        "source_restaurants": len(validation["restaurants"]),
        "source_start": min(r["first_date"] for r in validation["restaurants"]),
        "source_end": max(r["last_date"] for r in validation["restaurants"]),
        "training_range": report["splits"]["train"],
        "test_range": report["splits"]["test"],
        "training_rows": report["training_rows"],
        "test": report["evaluation"]["test"],
        "coverage": coverage,
        "items": [
            {
                "restaurant_key": x["restaurant_key"],
                "menu_item_key": x["menu_item_key"],
                "name": x["item_name"],
                "validation_days": next(
                    y["rows"]
                    for y in report["evaluation"]["validation"]["by_item"]
                    if y["menu_item_key"] == x["menu_item_key"]
                ),
            }
            for x in selected
        ],
        "series": json.loads(test.to_json(orient="records")),
        "limitations": report["limitations"],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(output)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=REPO / "ml/reports/indian-takeaway-clean-v1"
    )
    parser.add_argument(
        "--experiment", type=Path, default=REPO / "ml/reports/takeaway-experiment-v1"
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
                "source_rows": result["source_rows"],
            }
        )
    )


if __name__ == "__main__":
    main()
