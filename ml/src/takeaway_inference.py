"""Offline research inference for recorded orders, separate from ForecastService."""

import argparse
import json
import pickle
import warnings
from datetime import date, datetime
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.exceptions import InconsistentVersionWarning
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from ml.src.features.takeaway import (
    FEATURE_VERSION,
    FEATURES,
    build_panel,
    validate_observed,
)
from ml.src.training.train_takeaway import MODEL_VERSION


class TakeawayForecastError(ValueError):
    """The offline research request cannot be supported by this artifact/history."""


def calendar_date(value):
    if isinstance(value, datetime):
        raise TakeawayForecastError("Use a YYYY-MM-DD calendar date, not a timestamp")
    if isinstance(value, date):
        return value
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise TakeawayForecastError("Use a YYYY-MM-DD calendar date") from exc
    if parsed.isoformat() != value:
        raise TakeawayForecastError("Use a YYYY-MM-DD calendar date")
    return parsed


class TakeawayExperimentService:
    """Load only trusted local joblib files. Never load a user-uploaded model.

    This interface deliberately uses source keys and an explicit research
    envelope. It does not implement the backend's completed-sales API contract.
    """

    def __init__(self, model_path, restaurant_key, history):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", InconsistentVersionWarning)
                artifact = joblib.load(model_path)
            if not isinstance(artifact, dict):
                raise TypeError("Expected a model dictionary")
            meta, pipeline = artifact["metadata"], artifact["pipeline"]
            if not isinstance(meta, dict) or not isinstance(pipeline, Pipeline):
                raise TypeError("Expected pipeline and metadata")
            if (
                meta["model_version"] != MODEL_VERSION
                or meta["feature_version"] != FEATURE_VERSION
                or meta["features"] != FEATURES
            ):
                raise ValueError("Incompatible recorded-order feature contract")
            if meta["runtime"]["scikit-learn"] != version("scikit-learn"):
                raise ValueError("Incompatible scikit-learn version")
            if (
                meta["production_ready"] is not False
                or meta["target"] != "recorded_order_quantity_on_observed_days"
            ):
                raise ValueError(
                    "Expected an explicitly nonproduction research artifact"
                )
            selected = {
                (x["restaurant_key"], x["menu_item_key"])
                for x in meta["selected_items"]
            }
            validated = {
                (x["restaurant_key"], x["menu_item_key"])
                for x in meta["evaluation"]["validation"]["by_item"]
                if x["rows"] > 0
            }
            if not selected or not validated or not validated.issubset(selected):
                raise ValueError("Invalid validated item scope")
            if restaurant_key not in {r for r, _ in selected}:
                raise ValueError("Restaurant is not in this artifact")
            cutoff = calendar_date(meta["selection_cutoff"])
            if cutoff <= calendar_date(meta["training_label_end"]):
                raise ValueError("Selection must follow training")
            if meta["preferred_method_on_validation"] not in ("baseline", "model"):
                raise ValueError("Unknown preferred method")
            check_is_fitted(pipeline)
            if list(pipeline.feature_names_in_) != FEATURES:
                raise ValueError("Pipeline columns do not match metadata")
            data = validate_observed(history)
            scoped = data.loc[data.restaurant_key == restaurant_key].copy(deep=True)
            if scoped.empty:
                raise ValueError("No history for the requested restaurant")
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            EOFError,
            pickle.UnpicklingError,
            InconsistentVersionWarning,
        ) as exc:
            raise TakeawayForecastError(
                f"Cannot use this research artifact/history: {exc}"
            ) from exc
        self._pipeline, self._metadata, self._history = pipeline, meta, scoped
        self._selected, self._validated, self._cutoff = selected, validated, cutoff
        self.restaurant_key = restaurant_key

    def forecast(self, target_date, menu_item_key):
        target = calendar_date(target_date)
        pair = (self.restaurant_key, menu_item_key)
        if pair not in self._selected:
            raise TakeawayForecastError("Unknown restaurant/item source key")
        if pair not in self._validated:
            raise TakeawayForecastError("Item has no eligible validation evidence")
        if target <= self._cutoff:
            raise TakeawayForecastError(
                "Target must follow the validation-selection cutoff"
            )
        history = self._history.loc[self._history.menu_item_key == menu_item_key]
        stamp = pd.Timestamp(target)
        if history.empty or history.date.max() != stamp - pd.Timedelta(days=1):
            raise TakeawayForecastError(
                "Target must be the day after this item's latest record; stale/future history is unsupported"
            )
        features = build_panel(history, stamp, stamp)
        if not features.eligible_history.iloc[0]:
            raise TakeawayForecastError(
                "Need 28 consecutive recorded calendar days; missing days are not zero"
            )
        method = self._metadata["preferred_method_on_validation"]
        prediction = (
            float(features.lag_7.iloc[0])
            if method == "baseline"
            else float(self._pipeline.predict(features[FEATURES])[0])
        )
        if not np.isfinite(prediction) or prediction < 0:
            raise TakeawayForecastError("Invalid model prediction")
        return {
            "restaurant_key": self.restaurant_key,
            "menu_item_key": menu_item_key,
            "date": target.isoformat(),
            "predicted_recorded_quantity": prediction,
            "method": method,
            "model_version": MODEL_VERSION,
            "context": {
                "research_only": True,
                "production_ready": False,
                "target": self._metadata["target"],
                "completed_sales_verified": False,
                "completeness_verified": False,
                "history_through": history.date.max().date().isoformat(),
                "training_label_end": self._metadata["training_label_end"],
                "selection_cutoff": self._cutoff.isoformat(),
                "timezone": None,
            },
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--restaurant-key", required=True)
    parser.add_argument("--item-key", required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    try:
        service = TakeawayExperimentService(
            args.model, args.restaurant_key, pd.read_csv(args.history)
        )
        print(
            json.dumps(
                service.forecast(args.date, args.item_key), indent=2, allow_nan=False
            )
        )
    except TakeawayForecastError as exc:
        parser.exit(2, f"Research forecast unavailable: {exc}\n")


if __name__ == "__main__":
    main()
