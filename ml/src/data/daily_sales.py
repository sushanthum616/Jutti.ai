"""Validate the proposed daily menu-item sales dataset without repairing it silently."""

import argparse
import json
from pathlib import Path

import pandas as pd

COLUMNS = ("restaurant_id", "menu_item_id", "date", "quantity_sold", "is_synthetic")
KEY = ["restaurant_id", "menu_item_id", "date"]


def validate_daily_sales(frame: pd.DataFrame) -> dict:
    """Report schema, value, duplicate and date-gap errors for a daily sales panel.

    Gaps are checked within each item's observed date range. Missing rows are
    unknown observations, not zero sales. This does not prove source completeness.
    """
    errors = []
    report = {"valid": False, "rows": len(frame), "errors": errors}
    missing = sorted(set(COLUMNS) - set(frame.columns))
    if missing:
        errors.append(f"Missing columns: {', '.join(missing)}")
        return report
    if frame.empty:
        errors.append("Dataset contains no rows.")
        return report

    clean = frame.loc[:, COLUMNS].copy()
    for column in COLUMNS:
        if clean[column].isna().any():
            errors.append(f"{column}: missing values are not allowed.")

    for column in ("restaurant_id", "menu_item_id", "quantity_sold"):
        text = clean[column].astype("string")
        if not text.str.fullmatch(r"\d+").fillna(False).all():
            errors.append(f"{column}: expected whole nonnegative integers.")
            continue
        try:
            clean[column] = text.astype("int64")
        except (ValueError, OverflowError):
            errors.append(f"{column}: value exceeds supported integer range.")
            continue
        if column != "quantity_sold" and (clean[column] <= 0).any():
            errors.append(f"{column}: IDs must be positive.")

    dates = clean["date"].astype("string")
    parsed = pd.to_datetime(dates, format="%Y-%m-%d", errors="coerce")
    if (
        not dates.str.fullmatch(r"\d{4}-\d{2}-\d{2}").fillna(False).all()
        or parsed.isna().any()
    ):
        errors.append("date: expected a valid calendar date in YYYY-MM-DD format.")

    flags = clean["is_synthetic"].astype("string").str.lower()
    if not flags.isin(["true", "false"]).all():
        errors.append("is_synthetic: expected true or false.")
    elif flags.nunique() != 1:
        errors.append("Do not mix synthetic and real observations in one dataset.")

    if errors:
        return report

    clean["date"] = parsed
    duplicates = int(clean.duplicated(KEY).sum())
    if duplicates:
        errors.append(f"Found {duplicates} duplicate restaurant/item/date rows.")

    missing_days = 0
    for _, group in clean.groupby(["restaurant_id", "menu_item_id"]):
        expected = (group["date"].max() - group["date"].min()).days + 1
        missing_days += expected - group["date"].nunique()
    if missing_days:
        errors.append(
            f"Found {missing_days} missing item-days within observed ranges; "
            "investigate missing data before training, do not assume zero sales."
        )

    report.update(
        valid=not errors,
        date_start=parsed.min().date().isoformat(),
        date_end=parsed.max().date().isoformat(),
        restaurants=int(clean["restaurant_id"].nunique()),
        item_series=len(clean.groupby(["restaurant_id", "menu_item_id"])),
        quantity_sold_total=sum(int(value) for value in clean["quantity_sold"]),
        zero_sales_rows=int((clean["quantity_sold"] == 0).sum()),
        missing_item_days=int(missing_days),
        is_synthetic=bool(flags.iloc[0] == "true"),
    )
    return report


def main() -> None:
    """Validate a CSV and optionally save the same JSON report printed to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        frame = pd.read_csv(args.csv, dtype="string", keep_default_na=False)
        report = validate_daily_sales(frame)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        report = {"valid": False, "errors": [str(exc)]}
    output = json.dumps(report, indent=2) + "\n"
    if args.report:
        if args.report.resolve() == args.csv.resolve():
            parser.error("Report path must differ from the source CSV.")
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output)
    print(output, end="")
    raise SystemExit(0 if report["valid"] else 1)


if __name__ == "__main__":
    main()
