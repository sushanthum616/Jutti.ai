"""Demo sales report from replayed takeaway history, with dates shifted to the present.

Every date moves forward by the same whole number of weeks, so weekdays stay
correct ("last Saturday" is still a Saturday). Calendar months and seasons do
not line up with the original dates. Models are trained and scored on the real
source dates; only the displayed dates change. Amounts are in the source's
currency, which the supplied files do not state.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from ml.src.data.analyze_takeaway import verify_delivery
from ml.src.features.takeaway import KEY, validate_observed
from ml.src.features.takeaway_v2 import build_active_panel

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DISPLAY_END = "2026-12-05"  # Sat 5 Dec 2026, demo expo day
ITEM_HISTORY_START = "2017-01-01"
NOTICE = (
    "Replayed historical data: real takeaway orders recorded 2015-2019, with every "
    "date shifted forward by {weeks} weeks for the demo. Weekdays are preserved; "
    "months and seasons are not. Amounts are in the source currency, which the "
    "supplied files do not state."
)


def week_offset(source_end, display_end):
    """Days to add so `source_end` lands on `display_end`; whole weeks only."""
    days = (pd.Timestamp(display_end) - pd.Timestamp(source_end)).days
    if days < 0 or days % 7:
        raise ValueError(
            "display_end must be on or after the source end and on the same weekday "
            f"({pd.Timestamp(source_end):%A})"
        )
    return days


def restaurant_daily(lines):
    """Orders, units and amount per restaurant per recorded day."""
    daily = lines.groupby(["restaurant_key", "order_date"], as_index=False).agg(
        orders=("order_key", "nunique"),
        units=("quantity", "sum"),
        amount=("line_amount", "sum"),
    )
    daily["date"] = pd.to_datetime(daily.pop("order_date"))
    daily["amount"] = daily["amount"].round(2)
    return daily[["restaurant_key", "date", "orders", "units", "amount"]]


def item_daily(observed, selected, end):
    """Selected items per day: zero on active days without a sale, unknown otherwise."""
    panel = build_active_panel(observed, selected, ITEM_HISTORY_START, end)
    panel = panel.loc[panel.label_observed, KEY + ["quantity_observed"]]
    amounts = observed[KEY + ["line_amount_observed"]]
    panel = panel.merge(amounts, on=KEY, how="left", validate="one_to_one")
    panel["amount"] = panel.pop("line_amount_observed").fillna(0.0).round(2)
    panel = panel.rename(columns={"quantity_observed": "units"})
    panel["units"] = panel["units"].astype("int64")
    names = selected[KEY[:2] + ["item_name"]]
    return panel.merge(names, on=KEY[:2], validate="many_to_one")


def _window(frame, end, days):
    start = end - pd.Timedelta(days=days - 1)
    return frame.loc[frame.date.between(start, end)]


def _change(current, previous):
    return None if not previous else round(100 * (current - previous) / previous, 1)


def summarize(daily, items, end, offset, weeks):
    """Report sections in display dates; inputs are in source dates."""
    shift = pd.Timedelta(days=offset)
    display = lambda d: (d + shift).date().isoformat()
    week = pd.Timedelta(days=7)
    sections = []
    for restaurant, group in daily.groupby("restaurant_key", sort=True):
        periods = []
        for back in range(weeks - 1, -1, -1):
            stop = end - back * week
            rows = _window(group, stop, 7)
            periods.append(
                {
                    "start": display(stop - pd.Timedelta(days=6)),
                    "end": display(stop),
                    "recorded_days": len(rows),
                    "orders": int(rows.orders.sum()),
                    "units": int(rows.units.sum()),
                    "amount": round(float(rows.amount.sum()), 2),
                }
            )
        same_weekday = []
        for back in range(3, -1, -1):
            day = end - back * week
            row = group.loc[group.date == day]
            same_weekday.append(
                {
                    "date": display(day),
                    "recorded": not row.empty,
                    "orders": int(row.orders.sum()),
                    "units": int(row.units.sum()),
                    "amount": round(float(row.amount.sum()), 2),
                }
            )
        mine = items.loc[items.restaurant_key == restaurant]
        last = _window(mine, end, 7).groupby("item_name").units.sum()
        prior = _window(mine, end - week, 7).groupby("item_name").units.sum()
        top = [
            {
                "item": name,
                "units_last_7_days": int(units),
                "units_previous_7_days": int(prior.get(name, 0)),
                "change_percent": _change(units, prior.get(name, 0)),
            }
            for name, units in last.sort_values(ascending=False).head(10).items()
        ]
        current, previous = periods[-1], periods[-2]
        sections.append(
            {
                "restaurant_key": restaurant,
                "last_7_days": current,
                "previous_7_days": previous,
                "change_percent": {
                    k: _change(current[k], previous[k])
                    for k in ("orders", "units", "amount")
                },
                "weekly": periods,
                "same_weekday_history": same_weekday,
                "top_items_last_7_days": top,
            }
        )
    return sections


def model_summary(evaluation, offset):
    shift = pd.Timedelta(days=offset)
    test = evaluation["evaluation"]["test"]
    start, stop = (pd.Timestamp(d) + shift for d in evaluation["splits"]["test"])
    base, model = test["baseline"]["mae_units"], test["model"]["mae_units"]
    return {
        "model_version": evaluation["model_version"],
        "production_ready": False,
        "items": len(evaluation["selected_items"]),
        "test_period_display": [start.date().isoformat(), stop.date().isoformat()],
        "test_item_days": test["rows"],
        "baseline_mae_units": round(base, 3),
        "model_mae_units": round(model, 3),
        "mae_reduction_percent": round(100 * (1 - model / base), 1),
        "items_beating_baseline": sum(
            row["model"]["mae_units"] < row["baseline"]["mae_units"]
            for row in test["by_item"]
            if row["model"] and row["baseline"]
        ),
    }


def render_markdown(value):
    def pct(x):
        return "n/a" if x is None else f"{x:+.1f}%"

    text = [
        "# RestroPilot demo sales report (replayed history)",
        "",
        f"> {value['notice']}",
        "",
        (
            f"Report date: **{value['display_end']}** "
            f"(real source date {value['source_end']})."
        ),
    ]
    for s in value["restaurants"]:
        last, prev = s["last_7_days"], s["previous_7_days"]
        text += [
            "",
            f"## {s['restaurant_key']}",
            "",
            "| Period | Orders | Units | Amount |",
            "| --- | ---: | ---: | ---: |",
            (
                f"| Last 7 days ({last['start']} to {last['end']}) | {last['orders']} | "
                f"{last['units']} | {last['amount']:.2f} |"
            ),
            (
                f"| Previous 7 days ({prev['start']} to {prev['end']}) | {prev['orders']} | "
                f"{prev['units']} | {prev['amount']:.2f} |"
            ),
            (
                f"| Change | {pct(s['change_percent']['orders'])} | "
                f"{pct(s['change_percent']['units'])} | {pct(s['change_percent']['amount'])} |"
            ),
            "",
            "### Weekly trend",
            "",
            "| Week | Recorded days | Orders | Units | Amount |",
            "| --- | ---: | ---: | ---: | ---: |",
            *[
                f"| {w['start']} to {w['end']} | {w['recorded_days']} | {w['orders']} | "
                f"{w['units']} | {w['amount']:.2f} |"
                for w in s["weekly"]
            ],
            "",
            "### Last four same weekdays",
            "",
            "| Date | Orders | Units | Amount |",
            "| --- | ---: | ---: | ---: |",
            *[
                f"| {d['date']} | {d['orders']} | {d['units']} | {d['amount']:.2f} |"
                if d["recorded"]
                else f"| {d['date']} | no records | | |"
                for d in s["same_weekday_history"]
            ],
            "",
            "### Top items, last 7 days (forecast items only)",
            "",
            "| Item | Units | Previous 7 days | Change |",
            "| --- | ---: | ---: | ---: |",
            *[
                f"| {t['item']} | {t['units_last_7_days']} | {t['units_previous_7_days']} | "
                f"{pct(t['change_percent'])} |"
                for t in s["top_items_last_7_days"]
            ],
        ]
    m = value["model"]
    text += [
        "",
        "## Forecast model accuracy",
        "",
        (
            f"`{m['model_version']}` (research experiment, not production). Test period "
            f"{m['test_period_display'][0]} to {m['test_period_display'][1]} in display "
            f"dates, {m['test_item_days']} item-days across {m['items']} items: mean "
            f"absolute error {m['model_mae_units']:.2f} units vs {m['baseline_mae_units']:.2f} "
            f"for the same-weekday-last-week baseline ({m['mae_reduction_percent']:.1f}% "
            f"lower). The model beat the baseline on {m['items_beating_baseline']} of "
            f"{m['items']} items."
        ),
    ]
    return "\n".join(text) + "\n"


def build_report(source, experiment, output, display_end=DEFAULT_DISPLAY_END, weeks=8):
    source, experiment, output = verify_delivery(source), Path(experiment), Path(output)
    if output.exists():
        raise FileExistsError("Choose a new report output directory")
    evaluation = json.loads((experiment / "evaluation.json").read_text())
    digest = hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest()
    if evaluation["input_manifest_sha256"] != digest:
        raise ValueError("Cleaned source does not belong to this experiment")
    lines = pd.read_csv(
        source / "restaurant_orders_clean.csv",
        usecols=[
            "restaurant_key",
            "order_key",
            "order_date",
            "quantity",
            "line_amount",
        ],
    )
    observed = validate_observed(pd.read_csv(source / "daily_item_sales_observed.csv"))
    selected = pd.DataFrame(evaluation["selected_items"])
    daily = restaurant_daily(lines)
    end = daily.date.max()
    offset = week_offset(end, display_end)
    items = item_daily(observed, selected, end)
    value = {
        "report_kind": "replayed_history_demo",
        "notice": NOTICE.format(weeks=offset // 7),
        "source_end": end.date().isoformat(),
        "display_end": pd.Timestamp(display_end).date().isoformat(),
        "display_offset_days": offset,
        "amount_currency": None,
        "restaurants": summarize(daily, items, end, offset, weeks),
        "model": model_summary(evaluation, offset),
    }
    output.mkdir(parents=True)
    shift = pd.Timedelta(days=offset)
    for name, frame in (
        ("daily_restaurant_sales.csv", daily),
        ("daily_item_sales.csv", items),
    ):
        frame = frame.rename(columns={"date": "source_date"})
        frame.insert(0, "display_date", (frame.source_date + shift).dt.date)
        frame["source_date"] = frame.source_date.dt.date
        frame.to_csv(output / name, index=False)
    (output / "sales_report.json").write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n"
    )
    (output / "sales_report.md").write_text(render_markdown(value))
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=REPO / "ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset",
    )
    parser.add_argument(
        "--experiment", type=Path, default=REPO / "ml/reports/takeaway-experiment-v2"
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--display-end", default=DEFAULT_DISPLAY_END)
    parser.add_argument("--weeks", type=int, default=8)
    args = parser.parse_args()
    value = build_report(
        args.source, args.experiment, args.output_dir, args.display_end, args.weeks
    )
    print(
        json.dumps(
            {
                "output": str(args.output_dir),
                "display_end": value["display_end"],
                "source_end": value["source_end"],
                "model": value["model"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
