"""Approved 2025 synthetic panel for the backend demo's two menu identities."""

import hashlib
import platform
from importlib.metadata import version

import numpy as np
import pandas as pd

from ml.src.data.daily_sales import COLUMNS, KEY, validate_daily_sales

DATASET_VERSION = "aligned-demo-2025-v1"
SEED = 42
DATES = pd.date_range("2025-01-01", "2025-12-31", freq="D")
ITEMS = (
    (1, "Rice and Chickpea Bowl", 30),
    (2, "Rice Side", 18),
)
WEEKDAY_MULTIPLIERS = (0.80, 0.85, 0.90, 1.00, 1.20, 1.40, 1.10)


def generate_aligned_sales() -> pd.DataFrame:
    """Make 730 new observations; never read or relabel the original fixture."""
    rng = np.random.Generator(np.random.PCG64(SEED))
    rows = []
    for day_index, day in enumerate(DATES):
        trend = 1 + 0.05 * day_index / 364
        for item_id, _name, base_mean in ITEMS:
            mean = base_mean * WEEKDAY_MULTIPLIERS[day.weekday()] * trend
            rows.append(
                (1, item_id, day.date().isoformat(), int(rng.poisson(mean)), True)
            )
    return pd.DataFrame(rows, columns=COLUMNS)


def csv_bytes(frame: pd.DataFrame) -> bytes:
    """Canonical UTF-8, LF, header, no index and lowercase synthetic flags."""
    export = frame.loc[:, COLUMNS].copy()
    export["is_synthetic"] = export["is_synthetic"].astype("string").str.lower()
    return export.to_csv(index=False, lineterminator="\n").encode("utf-8")


def validate_aligned_sales(frame: pd.DataFrame) -> dict:
    """Validate full approved coverage, including missing items/boundary dates."""
    report = validate_daily_sales(frame)
    if not report["valid"]:
        return report
    expected = {
        (1, item, day.date().isoformat()) for day in DATES for item, _, _ in ITEMS
    }
    actual = {
        (int(restaurant), int(item), str(day))
        for restaurant, item, day in frame[KEY].itertuples(index=False, name=None)
    }
    checks = {
        "exact_730_rows": len(frame) == 730,
        "exact_approved_keys": actual == expected,
        "all_synthetic": report["is_synthetic"] is True,
        "exact_columns": tuple(frame.columns) == COLUMNS,
    }
    report["approved_contract_checks"] = checks
    report["errors"].extend(name for name, passed in checks.items() if not passed)
    report["valid"] = not report["errors"]
    report["missing_approved_keys"] = len(expected - actual)
    report["unexpected_keys"] = len(actual - expected)
    report["by_item"] = [
        {
            "menu_item_id": item,
            "name": name,
            "rows": int((frame["menu_item_id"].astype("int64") == item).sum()),
        }
        for item, name, _ in ITEMS
    ]
    return report


def dataset_manifest(source: bytes) -> dict:
    """Record approval scope and every random-process/serialization parameter."""
    return {
        "dataset_version": DATASET_VERSION,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "approval_source": "Backend-owner confirmation supplied by the user in this task.",
        "restaurant": {
            "id": 1,
            "name": "RestroPilot Demo (Synthetic)",
            "timezone": "America/Los_Angeles",
        },
        "menu_items": [
            {"id": item, "name": name, "variant": None, "base_daily_mean": base}
            for item, name, base in ITEMS
        ],
        "mapping_scope": "Confirmed backend demo environment only; verify other environments.",
        "date_start": "2025-01-01",
        "date_end": "2025-12-31",
        "date_semantics": "Restaurant-local calendar dates, not UTC timestamps.",
        "rows": 730,
        "columns": list(COLUMNS),
        "is_synthetic": True,
        "provenance": "Newly generated daily aggregates; no source orders or database export.",
        "random_process": {
            "seed": SEED,
            "generator": "numpy.random.Generator",
            "bit_generator": "numpy.random.PCG64",
            "distribution": "One scalar rng.poisson(mean) call per item-day",
            "order": "Ascending dates; item 1 then item 2 within each date; no other RNG calls.",
            "weekday_order": "Monday through Sunday",
            "weekday_multipliers": list(WEEKDAY_MULTIPLIERS),
            "mean_formula": "base_daily_mean * weekday_multiplier * (1 + 0.05 * day_index / 364)",
            "day_index": "January 1 = 0; December 31 = 364",
            "calibration": "Arbitrary approved assumptions; not inferred from restaurant observations.",
        },
        "coverage": {
            "both_items_offered_daily": True,
            "records_complete": True,
            "unlimited_stock": True,
            "zero_meaning": "Offered item had no completed sales that day.",
            "excluded_effects": [
                "closures",
                "stockouts",
                "promotions",
                "holidays",
                "refunds",
                "availability changes",
            ],
            "real_data_policy": "Missing days remain unknown without authoritative coverage evidence.",
        },
        "sales_definition": "Completed-sale units; future export must use local completed_at dates, exclude open/cancelled orders and never substitute created_at.",
        "serialization": "UTF-8; LF; header; no index; lowercase true; fixed generation order.",
        "runtime": {
            "python": platform.python_version(),
            **{
                name: version(name)
                for name in ("numpy", "pandas", "scikit-learn", "joblib")
            },
        },
        "limitations": [
            "Synthetic process performance is not real restaurant forecasting accuracy.",
            "2025 data does not establish readiness for forecasts at today's date.",
            "No historical orders were inserted into or read from the development database.",
        ],
    }
