"""Forecast errors in units and as a volume-weighted percentage."""

import numpy as np
from numpy.typing import ArrayLike


def forecast_metrics(actual: ArrayLike, predicted: ArrayLike) -> dict:
    """Compute MAE and WAPE; WAPE is undefined when total actual sales is zero."""
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if actual.ndim != 1 or actual.shape != predicted.shape or actual.size == 0:
        raise ValueError("Expected equal, nonempty one-dimensional arrays.")
    if not np.isfinite(actual).all() or not np.isfinite(predicted).all():
        raise ValueError("Forecast metrics require finite values.")
    if (actual < 0).any() or (predicted < 0).any():
        raise ValueError("Sales quantities and predictions must be nonnegative.")
    errors = np.abs(actual - predicted)
    actual_total = float(actual.sum())
    return {
        "rows": int(actual.size),
        "mae_units": float(errors.mean()),
        "wape_percent": float(100 * errors.sum() / actual_total)
        if actual_total > 0
        else None,
        "actual_units": actual_total,
        "predicted_units": float(predicted.sum()),
        "zero_actual_rows": int((actual == 0).sum()),
    }
