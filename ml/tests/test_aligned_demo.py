"""Approved identity/coverage constraints and isolated experiment outputs."""

import hashlib
import json

import joblib
import pandas as pd
import pytest

from ml.src.data.aligned_demo import (
    csv_bytes,
    dataset_manifest,
    generate_aligned_sales,
    validate_aligned_sales,
)
from ml.src.training.train_aligned_demo import MODEL_VERSION, run_experiment


def test_approved_panel_round_trip_and_reproducibility(tmp_path):
    frame = generate_aligned_sales()
    data = csv_bytes(frame)
    assert data == csv_bytes(generate_aligned_sales())
    source = tmp_path / "daily_sales.csv"
    source.write_bytes(data)
    exported = pd.read_csv(source, dtype="string", keep_default_na=False)
    report = validate_aligned_sales(exported)
    assert report["valid"]
    assert all(report["approved_contract_checks"].values())
    assert report["rows"] == 730
    assert report["date_start"] == "2025-01-01"
    assert report["date_end"] == "2025-12-31"
    assert exported["is_synthetic"].unique().tolist() == ["true"]
    assert exported["menu_item_id"].tolist() == ["1", "2"] * 365
    manifest = dataset_manifest(data)
    assert manifest["source_sha256"] == hashlib.sha256(data).hexdigest()
    assert manifest["restaurant"]["timezone"] == "America/Los_Angeles"
    assert [item["name"] for item in manifest["menu_items"]] == [
        "Rice and Chickpea Bowl",
        "Rice Side",
    ]


@pytest.mark.parametrize(
    "corruption",
    [
        "first_day",
        "last_day",
        "entire_item",
        "wrong_id",
        "wrong_restaurant",
        "real",
        "duplicate",
        "negative",
        "fractional",
    ],
)
def test_rejects_incomplete_or_wrong_approved_panel(corruption):
    frame = generate_aligned_sales()
    if corruption == "first_day":
        frame = frame.iloc[2:]
    elif corruption == "last_day":
        frame = frame.iloc[:-2]
    elif corruption == "entire_item":
        frame = frame.loc[frame["menu_item_id"] == 1]
    elif corruption == "wrong_id":
        frame.loc[frame["menu_item_id"] == 2, "menu_item_id"] = 3
    elif corruption == "wrong_restaurant":
        frame["restaurant_id"] = 2
    elif corruption == "real":
        frame["is_synthetic"] = False
    elif corruption == "duplicate":
        frame = pd.concat([frame, frame.iloc[[0]]])
    else:
        frame["quantity_sold"] = frame["quantity_sold"].astype(object)
        frame.loc[0, "quantity_sold"] = -1 if corruption == "negative" else "1.5"
    assert not validate_aligned_sales(frame)["valid"]


def test_approved_means_seed_and_draw_order(monkeypatch):
    calls = []

    class FakeGenerator:
        def __init__(self, bit_generator):
            assert type(bit_generator).__name__ == "PCG64"

        def poisson(self, mean):
            calls.append(mean)
            return len(calls)

    monkeypatch.setattr("ml.src.data.aligned_demo.np.random.Generator", FakeGenerator)
    frame = generate_aligned_sales()
    assert len(calls) == 730
    # Both boundary dates are Wednesdays; item 1 is always drawn first.
    assert calls[:2] == pytest.approx([30 * 0.90, 18 * 0.90])
    assert calls[-2:] == pytest.approx([30 * 0.90 * 1.05, 18 * 0.90 * 1.05])
    # January 4 is Saturday, with index 3 of the fixed 0..364 trend.
    assert calls[6:8] == pytest.approx(
        [30 * 1.40 * (1 + 0.05 * 3 / 364), 18 * 1.40 * (1 + 0.05 * 3 / 364)]
    )
    assert frame["quantity_sold"].tolist() == list(range(1, 731))


def test_experiment_provenance_splits_parity_and_no_overwrite(tmp_path):
    existing = tmp_path / "original.joblib"
    existing.write_bytes(b"preserve original artifact")
    output = tmp_path / "new-experiment"
    report = run_experiment(output)
    assert existing.read_bytes() == b"preserve original artifact"
    assert report["model_version"] == MODEL_VERSION
    assert report["training"]["rows"] == 450
    assert report["splits"]["validation"]["start"] == "2025-09-11"
    assert report["splits"]["validation"]["end"] == "2025-11-05"
    assert report["splits"]["test"]["start"] == "2025-11-06"
    assert report["splits"]["test"]["end"] == "2025-12-31"
    for split in report["splits"].values():
        assert split["baseline"]["rows"] == split["model"]["rows"] == 112
        assert len(split["by_item"]) == 2
    model = joblib.load(output / f"{MODEL_VERSION}.joblib")
    assert model["metadata"] == report
    assert (
        report["source_sha256"]
        == hashlib.sha256((output / "daily_sales.csv").read_bytes()).hexdigest()
    )
    verification = json.loads((output / "verification.json").read_text())
    assert verification["test_predictions_checked"] == 112
    assert verification["saved_inference_parity_passed"]
    for line in (output / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    with pytest.raises(FileExistsError):
        run_experiment(output)
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before
