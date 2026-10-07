"""Audit cleaned input and describe training-period orders without inspecting test labels."""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from ml.src.features.takeaway import SPLITS, select_items, validate_observed


def verify_delivery(folder):
    folder = Path(folder)
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        if (
            Path(name).name != name
            or hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest
        ):
            raise ValueError(f"Delivery checksum mismatch: {name}")
    return folder


def analyze(source, output):
    source, output = verify_delivery(source), Path(output)
    if output.exists():
        raise FileExistsError("Choose a new analysis output directory")
    daily = validate_observed(pd.read_csv(source / "daily_item_sales_observed.csv"))
    names = pd.read_csv(source / "restaurant_products_clean.csv")[
        ["restaurant_key", "menu_item_key", "item_name"]
    ]
    ranking, selected = select_items(daily)
    ranking = ranking.merge(names, validate="one_to_one")
    selected = selected.merge(names, validate="one_to_one")
    train = daily.loc[daily.date.between(*SPLITS["train"])].copy()
    train["month"] = train.date.dt.strftime("%Y-%m")
    train["weekday"] = train.date.dt.dayofweek
    restaurant_days = train.groupby(
        ["restaurant_key", "date"], as_index=False
    ).quantity_observed.sum()
    restaurant_days["weekday"] = restaurant_days.date.dt.dayofweek
    monthly = train.groupby(["restaurant_key", "month"], as_index=False).agg(
        recorded_units=("quantity_observed", "sum"), recorded_days=("date", "nunique")
    )
    weekday = restaurant_days.groupby(
        ["restaurant_key", "weekday"], as_index=False
    ).agg(
        recorded_units=("quantity_observed", "sum"),
        recorded_days=("date", "size"),
        mean_units_per_recorded_day=("quantity_observed", "mean"),
    )
    lines = pd.read_csv(
        source / "restaurant_orders_clean.csv",
        keep_default_na=False,
        dtype={"raw_order_number": str, "raw_order_id": str},
    )
    lines = lines.loc[lines.order_date.between(*SPLITS["train"])]
    duplicates = lines.loc[lines.exact_duplicate_occurrence > 1]
    extremes = lines.sort_values(
        ["quantity", "source_line_key"], ascending=[False, True]
    ).head(20)
    stats = {
        "analysis_period": SPLITS["train"],
        "splits": SPLITS,
        "selection_period": ["2018-01-01", "2018-12-31"],
        "selected_items": selected.to_dict("records"),
        "training_source_lines": len(lines),
        "training_recorded_units": int(lines.quantity.sum()),
        "training_duplicate_excess_lines": len(duplicates),
        "training_duplicate_excess_units": int(duplicates.quantity.sum()),
        "training_max_line_quantity": int(lines.quantity.max()),
        "source_manifest_sha256": hashlib.sha256(
            (source / "manifest.json").read_bytes()
        ).hexdigest(),
        "policy": "Retain duplicates; no invented zeros, timezone, completed status or database mapping. Evaluate only observed labels with 28 recorded prior days.",
    }
    output.mkdir(parents=True)
    for name, frame in [
        ("item_ranking", ranking),
        ("selected_items", selected),
        ("monthly_orders", monthly),
        ("weekday_orders", weekday),
        ("largest_order_lines", extremes),
    ]:
        frame.to_csv(output / f"{name}.csv", index=False)
    (output / "analysis.json").write_text(json.dumps(stats, indent=2) + "\n")
    text = [
        "# Takeaway exploration and experiment selection",
        "",
        "Analysis covers 2017–2018 only. Validation/test labels did not determine restaurant, items, features or thresholds.",
        "",
        "## Selected items",
        "",
        "| Restaurant | Item | Recorded days in 2018 | Usable 28-day-history examples |",
        "| --- | --- | ---: | ---: |",
    ]
    for row in selected.to_dict("records"):
        text.append(
            f"| {row['restaurant_key']} | {row['item_name']} | {row['recorded_days']} | {row['usable_training_days']} |"
        )
    text += [
        "",
        "## Data review",
        "",
        f"Training-period recorded units: {stats['training_recorded_units']:,}. Duplicate excess: {len(duplicates)} lines, {stats['training_duplicate_excess_units']} units. Maximum line quantity: {stats['training_max_line_quantity']}.",
        "",
        "Large orders remain in the experiment: magnitude alone is not evidence of error. Duplicate candidates remain in the primary data and are removed only in a separately labeled sensitivity experiment.",
        "",
        "Monthly totals reflect recorded orders, and partial/missing days can depress them. Weekday means divide by days with records, not all calendar days. Neither proves demand or source completeness.",
        "",
        "See monthly_orders.csv, weekday_orders.csv and largest_order_lines.csv for the supporting values. Unknown item-days remain missing. Historical prices and catalogue prices are not model inputs.",
        "",
        "Training: 2017-01-01–2018-12-31; validation: 2019-01-01–2019-03-31; test: 2019-04-01–2019-07-31. Earlier records supply feature history only. August 2019 is excluded from scoring because the source ends mid-month.",
        "",
        "The saved analysis is descriptive. Evaluation must disclose calendar-day coverage and exclude target days with unknown labels without converting them to zero.",
    ]
    (output / "README.md").write_text("\n".join(text) + "\n")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.source, args.output_dir), indent=2))


if __name__ == "__main__":
    main()
