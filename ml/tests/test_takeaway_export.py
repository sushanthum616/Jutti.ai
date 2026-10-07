"""Do not publish a report from a different model as the active model's results."""

import json

import pytest

from ml.src.export_takeaway import export_summary


def test_export_rejects_unbound_report_before_writing(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    experiment = tmp_path / "experiment"
    experiment.mkdir()
    (experiment / "evaluation.json").write_text(json.dumps({"model_version": "other"}))
    monkeypatch.setattr("ml.src.export_takeaway.verify_delivery", lambda path: path)
    monkeypatch.setattr(
        "ml.src.export_takeaway.active_model_path", lambda: tmp_path / "model"
    )
    monkeypatch.setattr(
        "ml.src.export_takeaway.joblib.load",
        lambda _: {"metadata": {"model_version": "takeaway-observed-rf-v1"}},
    )
    output = tmp_path / "summary.json"
    with pytest.raises(ValueError, match="does not belong"):
        export_summary(source, experiment, output)
    assert not output.exists()
