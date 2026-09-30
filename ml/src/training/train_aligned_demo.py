"""Generate, validate and evaluate the approved dataset in a new output bundle."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml.src.data.aligned_demo import (
    DATASET_VERSION,
    ITEMS,
    csv_bytes,
    dataset_manifest,
    generate_aligned_sales,
    validate_aligned_sales,
)
from ml.src.data.daily_sales import KEY
from ml.src.evaluation.baseline import evaluate_baseline
from ml.src.inference import ForecastService
from ml.src.training.train_demand import train_and_evaluate

MODEL_VERSION = "demand-random-forest-aligned-demo-2025-v1"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def render_results(report: dict) -> str:
    lines = [
        "# Aligned synthetic demo: validation and evaluation",
        "",
        "Synthetic process results only; not real restaurant forecasting accuracy.",
        "The 2025 history does not establish readiness for today's forecasts.",
        "",
        f"Dataset: `{DATASET_VERSION}`; model: `{MODEL_VERSION}`.",
        f"CSV SHA-256: `{report['source_sha256']}`.",
        f"Selected configuration: `{report['selected_configuration']['name']}` by validation MAE.",
        "No candidate changes, test-based tuning or validation/test refit.",
        "",
        "## Dates and protocol",
        "",
        "History: 2025-01-01 to 2025-09-10 (506 rows).",
        "Feature warm-up: January 1–28 (56 rows). Training labels: January 29–September 10 (450 rows).",
        "Validation: September 11–November 5 (112 rows). Test: November 6–December 31 (112 rows).",
        "Rolling one-day-ahead evaluation: earlier holdout actuals become available for later days.",
        "Both methods score the same restaurant/item/date keys; this is not a fixed-origin 56-day forecast.",
        "",
        "## Overall and per-item metrics",
        "",
        "MAE is units per item-day; WAPE is an error percentage, not accuracy.",
        "",
        "| Split | Item | Method | MAE | WAPE (%) |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    names = {item: name for item, name, _ in ITEMS}
    for split, values in report["splits"].items():
        for label, metrics in [
            ("Overall", values),
            *[(names[item["menu_item_id"]], item) for item in values["by_item"]],
        ]:
            for method in ("baseline", "model"):
                score = metrics[method]
                wape = score["wape_percent"]
                display = "undefined" if wape is None else f"{wape:.4f}"
                lines.append(
                    f"| {split} | {label} | {method} | {score['mae_units']:.4f} | {display} |"
                )
    lines.extend(
        [
            "",
            f"Beats baseline on validation: **{report['beats_baseline_on_validation']}**.",
            "",
            "## Verification and files",
            "",
            "Generation was repeated and CSV bytes matched. The exported CSV passed full 730-key coverage validation.",
            "Saved-model inference matched every test prediction using historical data only.",
            "`manifest.json` records mappings, RNG, seed, versions, assumptions and serialization.",
            "`validation_report.json` records coverage and reproducibility. `evaluation.json` contains full-precision metrics.",
            "`baseline_report.json` and `predictions.csv` support independent inspection.",
            "`verification.json` records inference parity; `SHA256SUMS` covers all bundle files except itself.",
            "The separately named joblib artifact was newly fitted, not reused from the old fictional-item model.",
            "",
            "No database changes or forecast API integration are included. The item mapping is environment-specific.",
            "The existing inference service checks IDs and synthetic provenance, but cannot distinguish different",
            "synthetic datasets sharing the same IDs. Consumers must select this artifact and its manifest explicitly.",
        ]
    )
    return "\n".join(lines) + "\n"


def run_experiment(output_dir: Path) -> dict:
    """Refuse any existing destination; all generated outputs live in one bundle."""
    output_dir.mkdir(parents=True, exist_ok=False)
    source = csv_bytes(generate_aligned_sales())
    if source != csv_bytes(generate_aligned_sales()):
        raise ValueError("Generation is not byte reproducible.")
    sales = pd.read_csv(BytesIO(source), dtype="string", keep_default_na=False)
    validation = validate_aligned_sales(sales)
    if not validation["valid"]:
        raise ValueError(validation["errors"])
    validation["repeated_generation_bytes_match"] = True
    validation["source_sha256"] = sha256(source)
    manifest = dataset_manifest(source)
    manifest["generator_sources_sha256"] = {
        str(path.relative_to(Path(__file__).resolve().parents[3])): sha256(
            path.read_bytes()
        )
        for path in [
            Path(__file__).resolve(),
            Path(__file__).resolve().parents[1] / "data/aligned_demo.py",
        ]
    }
    write_json(output_dir / "manifest.json", manifest)
    (output_dir / "daily_sales.csv").write_bytes(source)
    write_json(output_dir / "validation_report.json", validation)

    baseline, baseline_predictions = evaluate_baseline(sales, 56, 56)
    report, predictions, artifact = train_and_evaluate(sales, 56, 56)
    pd.testing.assert_frame_equal(predictions[KEY], baseline_predictions[KEY])
    np.testing.assert_array_equal(
        predictions["baseline_prediction"], baseline_predictions["predicted_quantity"]
    )
    report.update(
        model_version=MODEL_VERSION,
        source_sha256=sha256(source),
        dataset_manifest=manifest,
        dataset_manifest_sha256=sha256((output_dir / "manifest.json").read_bytes()),
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
    )
    baseline["source_sha256"] = sha256(source)
    predictions["model_version"] = MODEL_VERSION
    model_path = output_dir / f"{MODEL_VERSION}.joblib"
    joblib.dump(artifact, model_path)
    # Validation rows are selection data, so use test rows for honest saved inference.
    count = 0
    for day, rows in predictions.loc[predictions["split"] == "test"].groupby("date"):
        history = sales.loc[sales["date"] < day.date().isoformat()]
        service = ForecastService(model_path, 1, history)
        for row in rows.itertuples(index=False):
            result = service.forecast_demand(day.date(), int(row.menu_item_id))
            np.testing.assert_allclose(
                result.predicted_quantity, row.model_prediction, rtol=0, atol=1e-12
            )
            count += 1
    verification = {
        "test_predictions_checked": count,
        "max_allowed_absolute_difference": 1e-12,
        "saved_inference_parity_passed": True,
        "baseline_model_keys_identical": True,
        "model_sha256": sha256(model_path.read_bytes()),
        "next_day_demo": [
            ForecastService(model_path, 1, sales)
            .forecast_demand("2026-01-01", item)
            .to_dict()
            for item, _, _ in ITEMS
        ],
        "note": "January 1, 2026 demo only; not a forecast for today's date.",
    }
    write_json(output_dir / "evaluation.json", report)
    write_json(output_dir / "baseline_report.json", baseline)
    write_json(output_dir / "verification.json", verification)
    predictions.to_csv(
        output_dir / "predictions.csv",
        index=False,
        date_format="%Y-%m-%d",
        lineterminator="\n",
    )
    (output_dir / "report.md").write_text(render_results(report), encoding="utf-8")
    checksums = [
        f"{sha256(path.read_bytes())}  {path.name}"
        for path in sorted(output_dir.iterdir())
        if path.is_file()
    ]
    (output_dir / "SHA256SUMS").write_text(
        "\n".join(checksums) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("ml/reports/aligned-demo-2025")
    )
    args = parser.parse_args()
    try:
        report = run_experiment(args.output_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(render_results(report))
    print(f"Saved new dataset/model bundle to {args.output_dir}.")


if __name__ == "__main__":
    main()
