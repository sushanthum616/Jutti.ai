"""Load a trusted local artifact once and forecast the next day without training."""

import argparse
import json
import math
import pickle
import warnings
from dataclasses import asdict, dataclass
from datetime import date, datetime
from importlib.metadata import version
from pathlib import Path

import joblib
import pandas as pd
from sklearn.exceptions import InconsistentVersionWarning, NotFittedError
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from ml.src.data.daily_sales import validate_daily_sales
from ml.src.features.demand import (
    FEATURE_COLUMNS,
    FEATURE_VERSION,
    build_next_day_features,
)


class ForecastError(ValueError):
    """Actionable forecast input, history or model compatibility failure."""


@dataclass(frozen=True)
class ForecastResult:
    """The team's four-field forecast shape; quantities are unrounded estimates."""

    menu_item_id: int
    date: str
    predicted_quantity: float
    model_version: str

    def to_dict(self) -> dict:
        """Return a JSON-serializable forecast with ISO calendar date."""
        return asdict(self)


def _parse_date(value: date | str) -> date:
    if isinstance(value, datetime):
        raise ForecastError("Use a local calendar date, not a timestamp.")
    if isinstance(value, date):
        return value
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ForecastError("Target date must be a valid YYYY-MM-DD date.") from exc
    if parsed.isoformat() != value:
        raise ForecastError("Target date must use YYYY-MM-DD format.")
    return parsed


def _positive_id(value: int, name: str) -> None:
    if type(value) is not int or value <= 0:
        raise ForecastError(f"{name} must be a positive integer.")


class ForecastService:
    """Restaurant-scoped inference over a supplied, finalized sales snapshot.

    Load only trusted joblib artifacts. The backend will provide authenticated
    restaurant context and history; this offline class does not query a database.
    Create a new instance for a newer history snapshot. There are no fit calls.
    """

    def __init__(
        self, model_path: str | Path, restaurant_id: int, history: pd.DataFrame
    ) -> None:
        _positive_id(restaurant_id, "restaurant_id")
        report = validate_daily_sales(history)
        if not report["valid"]:
            raise ForecastError("Invalid sales history: " + "; ".join(report["errors"]))
        self.restaurant_id = restaurant_id
        self._history = history.copy(deep=True)
        for column in ("restaurant_id", "menu_item_id"):
            self._history[column] = self._history[column].astype("int64")
        self._history = self._history.loc[
            self._history["restaurant_id"] == restaurant_id
        ].copy()
        if self._history.empty:
            raise ForecastError("No history for the requested restaurant.")
        self.is_synthetic = report["is_synthetic"]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", InconsistentVersionWarning)
                artifact = joblib.load(model_path)
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            EOFError,
            ImportError,
            AttributeError,
            pickle.UnpicklingError,
            InconsistentVersionWarning,
        ) as exc:
            raise ForecastError(
                f"Cannot load the trusted model artifact: {exc}"
            ) from exc
        self._validate_artifact(artifact)

    def _validate_artifact(self, artifact: object) -> None:
        if not isinstance(artifact, dict):
            raise ForecastError("Model artifact must contain pipeline and metadata.")
        metadata = artifact.get("metadata")
        pipeline = artifact.get("pipeline")
        if not isinstance(metadata, dict) or not isinstance(pipeline, Pipeline):
            raise ForecastError(
                "Model artifact must contain a sklearn Pipeline and metadata."
            )
        if (
            metadata.get("feature_version") != FEATURE_VERSION
            or metadata.get("features") != FEATURE_COLUMNS
        ):
            raise ForecastError(
                "Model feature schema is incompatible with this inference code."
            )
        runtime = metadata.get("runtime", {})
        if not isinstance(runtime, dict) or runtime.get("scikit-learn") != version(
            "scikit-learn"
        ):
            raise ForecastError(
                "Model scikit-learn version does not match the current environment."
            )
        if (
            type(metadata.get("is_synthetic")) is not bool
            or metadata["is_synthetic"] != self.is_synthetic
        ):
            raise ForecastError(
                "Model and history must have matching synthetic/real provenance."
            )
        model_version = metadata.get("model_version")
        if not isinstance(model_version, str) or not model_version.strip():
            raise ForecastError("Model version is missing.")
        try:
            trained_through = _parse_date(metadata["training"]["last_label_date"])
            selected_through = _parse_date(metadata["splits"]["validation"]["end"])
            if selected_through <= trained_through:
                raise ValueError("Model selection must follow training")
            # The saved evaluator includes every trained series in each holdout.
            entries = metadata["splits"]["validation"]["by_item"]
            pairs = set()
            for entry in entries:
                restaurant, item = entry["restaurant_id"], entry["menu_item_id"]
                _positive_id(restaurant, "artifact restaurant_id")
                _positive_id(item, "artifact menu_item_id")
                pairs.add((restaurant, item))
            if not pairs:
                raise ValueError("No trained restaurant/item pairs")
            check_is_fitted(pipeline)
            if list(pipeline.feature_names_in_) != FEATURE_COLUMNS:
                raise ValueError("Pipeline input features differ from metadata")
        except (KeyError, TypeError, AttributeError, ValueError, NotFittedError) as exc:
            raise ForecastError(
                f"Invalid or unfitted artifact metadata: {exc}"
            ) from exc
        self._pipeline = pipeline
        self._known_pairs = pairs
        self.trained_through = trained_through
        self.selected_through = selected_through
        self.model_version = model_version

    def forecast_demand(
        self, target_date: date | str, menu_item_id: int
    ) -> ForecastResult:
        """Predict the day immediately after this item's most recent historical day.

        Reject unknown series, gaps, insufficient history and dates within the
        model's training labels. No fallback, retraining or stock action is implied.
        """
        _positive_id(menu_item_id, "menu_item_id")
        target = _parse_date(target_date)
        if target <= self.trained_through:
            raise ForecastError("Target must be after the model's training period.")
        if target <= self.selected_through:
            raise ForecastError(
                "Target must be after the model's validation selection period."
            )
        if (self.restaurant_id, menu_item_id) not in self._known_pairs:
            raise ForecastError(
                "Restaurant/menu item pair was not present in model training."
            )
        try:
            features = build_next_day_features(
                self._history, target, self.restaurant_id, menu_item_id
            )
            quantity = float(self._pipeline.predict(features)[0])
        except (ValueError, TypeError, OverflowError) as exc:
            raise ForecastError(f"Cannot compute forecast: {exc}") from exc
        if not math.isfinite(quantity) or quantity < 0:
            raise ForecastError("Model returned an invalid sales prediction.")
        return ForecastResult(
            menu_item_id, target.isoformat(), quantity, self.model_version
        )


def main() -> None:
    """Print a forecast plus explicit restaurant and synthetic-data context."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history_csv", type=Path)
    parser.add_argument(
        "--model", type=Path, default=Path("ml/models/demand-random-forest-v1.joblib")
    )
    parser.add_argument("--restaurant-id", type=int, required=True)
    parser.add_argument("--menu-item-id", type=int, required=True)
    parser.add_argument(
        "--date", required=True, help="Next local calendar date (YYYY-MM-DD)."
    )
    args = parser.parse_args()
    try:
        history = pd.read_csv(args.history_csv, dtype="string", keep_default_na=False)
        service = ForecastService(args.model, args.restaurant_id, history)
        result = service.forecast_demand(args.date, args.menu_item_id)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "forecast": result.to_dict(),
                "context": {
                    "restaurant_id": service.restaurant_id,
                    "is_synthetic": service.is_synthetic,
                    "trained_through": service.trained_through.isoformat(),
                    "selected_through": service.selected_through.isoformat(),
                    "note": "Demo forecast from synthetic data; not real restaurant demand."
                    if service.is_synthetic
                    else "Expected units sold; no uncertainty interval is provided.",
                },
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
