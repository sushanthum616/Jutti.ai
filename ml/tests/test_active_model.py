"""The active model must never fall back to a retired synthetic artifact."""

import json

import joblib
import pytest

from ml.src.active_model import MODEL_VERSION, activate, active_model_path


def test_registry_binds_exact_artifact_and_rejects_changed_bytes(tmp_path):
    artifact = tmp_path / "takeaway.joblib"
    registry = tmp_path / "active.json"
    joblib.dump(
        {
            "metadata": {
                "model_version": MODEL_VERSION,
                "production_ready": False,
                "input_manifest_sha256": "a" * 64,
            }
        },
        artifact,
    )
    activate(artifact, registry)
    assert active_model_path(registry) == artifact
    artifact.write_bytes(artifact.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="checksum"):
        active_model_path(registry)


def test_synthetic_and_external_artifacts_are_rejected(tmp_path):
    artifact = tmp_path / "old.joblib"
    registry = tmp_path / "active.json"
    joblib.dump(
        {
            "metadata": {
                "model_version": "demand-random-forest-v1",
                "production_ready": False,
            }
        },
        artifact,
    )
    with pytest.raises(ValueError, match="synthetic"):
        activate(artifact, registry)
    assert not registry.exists()
    registry.write_text(
        json.dumps(
            {
                "model_version": MODEL_VERSION,
                "dataset_kind": "supplied_takeaway_orders",
                "artifact_path": "../outside.joblib",
            }
        )
    )
    with pytest.raises(ValueError, match="inside"):
        active_model_path(registry)
