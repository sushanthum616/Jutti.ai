"""Primary ML entry point: the activated takeaway recorded-order model only."""

import argparse
import json
from pathlib import Path

import pandas as pd

from ml.src.active_model import active_model_path
from ml.src.takeaway_inference import TakeawayExperimentService, TakeawayForecastError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("--restaurant-key", required=True)
    parser.add_argument("--item-key", required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    try:
        service = TakeawayExperimentService(
            active_model_path(), args.restaurant_key, pd.read_csv(args.history)
        )
        print(
            json.dumps(
                service.forecast(args.date, args.item_key), indent=2, allow_nan=False
            )
        )
    except (TakeawayForecastError, OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Takeaway forecast unavailable: {exc}\n")


if __name__ == "__main__":
    main()
