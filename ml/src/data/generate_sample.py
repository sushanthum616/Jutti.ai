"""Generate explicitly synthetic daily sales for pipeline development only."""

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ml.src.data.daily_sales import COLUMNS, validate_daily_sales

# Arbitrary demonstration parameters; these do not describe a real restaurant.
BASE_DAILY_QUANTITIES = {1: 35, 2: 25, 3: 18, 4: 12, 5: 45}
WEEKDAY_MULTIPLIERS = (0.8, 0.85, 0.9, 1.0, 1.3, 1.5, 1.2)


def generate_sample(
    start: date = date(2025, 1, 1), days: int = 365, seed: int = 42
) -> pd.DataFrame:
    """Create a complete daily panel for five fictional items at restaurant 1."""
    if days < 1:
        raise ValueError("days must be positive")
    rng = np.random.default_rng(seed)
    rows = []
    for offset, day in enumerate(pd.date_range(start, periods=days, freq="D")):
        trend = 1 + 0.1 * offset / max(days - 1, 1)
        for item_id, base_quantity in BASE_DAILY_QUANTITIES.items():
            mean = base_quantity * WEEKDAY_MULTIPLIERS[day.weekday()] * trend
            rows.append(
                (1, item_id, day.date().isoformat(), int(rng.poisson(mean)), True)
            )
    return pd.DataFrame(rows, columns=COLUMNS)


def main() -> None:
    """Write demo CSV data; refuse to overwrite an existing file by default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 1, 1))
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/sample/generated/synthetic_daily_sales.csv"),
    )
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        frame = generate_sample(args.start, args.days, args.seed)
        report = validate_daily_sales(frame)
        if not report["valid"]:
            raise ValueError(report["errors"])
        args.output.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(args.output, index=False, mode="w" if args.overwrite else "x")
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(f"Wrote {len(frame)} SYNTHETIC rows to {args.output} (seed={args.seed}).")
    print("For pipeline development only; not evidence of real forecasting accuracy.")


if __name__ == "__main__":
    main()
