"""Resolve the explicitly selected, checksum-bound takeaway model."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "active-model.json"
MODEL_VERSION = "takeaway-observed-rf-v1"


def active_model_path(registry=REGISTRY):
    registry = Path(registry)
    config = json.loads(registry.read_text())
    if (
        config.get("model_version") != MODEL_VERSION
        or config.get("dataset_kind") != "supplied_takeaway_orders"
    ):
        raise ValueError("Only the supplied takeaway model is supported")
    path = (registry.parent / config["artifact_path"]).resolve()
    if not path.is_relative_to(registry.parent.resolve()):
        raise ValueError("Active artifact must be inside the ML workspace")
    if hashlib.sha256(path.read_bytes()).hexdigest() != config["artifact_sha256"]:
        raise ValueError(
            "Active model checksum mismatch; explicitly activate a verified new run"
        )
    return path


def activate(artifact_path, registry=REGISTRY):
    import joblib

    path, registry = Path(artifact_path).resolve(), Path(registry)
    if not path.is_relative_to(registry.parent.resolve()):
        raise ValueError("Model must be inside the ML workspace")
    artifact = joblib.load(path)  # Trusted locally trained artifacts only.
    meta = artifact["metadata"]
    if (
        meta.get("model_version") != MODEL_VERSION
        or meta.get("production_ready") is not False
    ):
        raise ValueError("Cannot activate a synthetic or incompatible model")
    value = {
        "model_version": MODEL_VERSION,
        "dataset_kind": "supplied_takeaway_orders",
        "artifact_path": path.relative_to(registry.parent.resolve()).as_posix(),
        "artifact_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "input_manifest_sha256": meta["input_manifest_sha256"],
        "production_ready": False,
    }
    registry.write_text(json.dumps(value, indent=2) + "\n")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "artifact", type=Path, help="Trusted, locally trained takeaway artifact"
    )
    args = parser.parse_args()
    print(json.dumps(activate(args.artifact), indent=2))


if __name__ == "__main__":
    main()
