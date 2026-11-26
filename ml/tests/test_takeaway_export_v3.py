"""v3 export: chart rows and scores agree, forecast keeps demo dates, bad inputs fail."""

import ast
import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from ml.src.export_takeaway_v3 import DEMO_RESTAURANT_NAMES, export_summary

ITEM = {"restaurant_key": "takeaway_r1", "menu_item_key": "a", "item_name": "Naan"}


def _setup(
    tmp_path, monkeypatch, display_end="2026-12-05", model="takeaway-horizon-rf-v3"
):
    source, experiment = tmp_path / "source", tmp_path / "experiment"
    source.mkdir(), experiment.mkdir()
    (source / "manifest.json").write_text("{}")
    (source / "validation_report.json").write_text(
        json.dumps(
            {
                "order_rows_preserved": 10,
                "catalog_rows_preserved": 2,
                "restaurants": [
                    {"first_date": "2017-01-01", "last_date": "2019-08-03"}
                ],
            }
        )
    )
    digest = hashlib.sha256(b"{}").hexdigest()
    metric = {"rows": 2, "mae_units": 1.0, "wape_percent": 10.0}
    (experiment / "evaluation.json").write_text(
        json.dumps(
            {
                "model_version": model,
                "input_manifest_sha256": digest,
                "selected_items": [ITEM],
                "training_rows": 5,
                "splits": {
                    "train": ["2017-01-01", "2018-12-31"],
                    "test": ["2019-04-01", "2019-04-02"],
                },
                "evaluation": {
                    "test": {"rows": 4, "baseline": metric, "model": metric}
                },
                "forward_forecast": {
                    "origin_date": "2019-08-03",
                    "display_end": "2026-12-05",
                    "rows": 1,
                },
                "limitations": ["Research only."],
            }
        )
    )
    pd.DataFrame(
        [
            # Horizon 1 test rows (exported), a horizon 2 row (not exported), validation.
            ("takeaway_r1", "a", 1, "2019-04-01", 4.0, "test", 2.0, 4.0),
            ("takeaway_r1", "a", 1, "2019-04-02", 6.0, "test", 6.0, 3.0),
            ("takeaway_r1", "a", 2, "2019-04-02", 6.0, "test", 0.0, 0.0),
            ("takeaway_r1", "a", 1, "2019-01-05", 1.0, "validation", 1.0, 1.0),
        ],
        columns=[
            "restaurant_key",
            "menu_item_key",
            "horizon",
            "date",
            "quantity_observed",
            "split",
            "baseline_prediction",
            "model_prediction",
        ],
    ).to_csv(experiment / "predictions.csv", index=False)
    pd.DataFrame(
        [
            {
                "display_date": "2026-12-06",
                "restaurant_key": "takeaway_r1",
                "menu_item_key": "a",
                "origin_date": "2019-08-03",
                "horizon": 1,
                "date": "2019-08-04",
                "target_weekday": "Sunday",
                "baseline_prediction": 5.0,
                "model_prediction": 4.5,
                "item_name": "Naan",
                "display_origin_date": display_end,
            }
        ]
    ).to_csv(experiment / "forward_forecast.csv", index=False)
    monkeypatch.setattr("ml.src.export_takeaway_v3.verify_delivery", lambda path: path)
    return source, experiment, tmp_path / "summary.json"


def test_export_scores_the_exported_one_day_rows_and_keeps_demo_dates(
    tmp_path, monkeypatch
):
    value = export_summary(*_setup(tmp_path, monkeypatch))
    assert [r["date"] for r in value["series"]] == ["2019-04-01", "2019-04-02"]
    assert value["test"]["rows"] == 2
    assert value["test"]["model"]["mae_units"] == pytest.approx(1.5)  # |4-4|, |3-6|
    assert value["test"]["baseline"]["mae_units"] == pytest.approx(1.0)  # |2-4|, |6-6|
    assert value["test_all_horizons"]["rows"] == 4
    assert value["items"][0]["validation_days"] == 1
    assert value["coverage"][0]["scored_days"] == 2
    assert value["forward"]["origin_date"] == "2026-12-05"
    assert value["forward"]["rows"][0]["date"] == "2026-12-06"
    assert value["forward"]["restaurants"] == [
        {"restaurant_key": "takeaway_r1", "name": DEMO_RESTAURANT_NAMES["takeaway_r1"]}
    ]
    assert value["production_ready"] is False


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"model": "takeaway-observed-rf-v1"}, "Expected a takeaway-horizon-rf-v3"),
        ({"display_end": "2026-11-14"}, "do not match"),
    ],
)
def test_export_refuses_mismatched_inputs_before_writing(
    tmp_path, monkeypatch, kwargs, message
):
    source, experiment, output = _setup(tmp_path, monkeypatch, **kwargs)
    with pytest.raises(ValueError, match=message):
        export_summary(source, experiment, output)
    assert not output.exists()


def test_restaurant_names_match_the_demo_loader():
    loader = Path(__file__).resolve().parents[2] / "backend/app/seed_takeaway.py"
    for node in ast.parse(loader.read_text()).body:
        if (
            isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", "") == "RESTAURANTS"
        ):
            assert ast.literal_eval(node.value) == DEMO_RESTAURANT_NAMES
            return
    raise AssertionError("RESTAURANTS not found in the demo loader")
