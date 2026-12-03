"""Date arithmetic the model is not trusted to do.

Named periods ("yesterday", "last_month", ...) are resolved here, in Python,
so the model only has to choose a name. All ranges are inclusive and weeks
start on Monday.
"""

import os
from datetime import date, datetime, timedelta
from typing import Literal, get_args
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "America/Los_Angeles"

Period = Literal[
    "today", "yesterday", "this_week", "last_week", "last_7_days", "this_month", "last_month"
]
PERIODS: tuple[str, ...] = get_args(Period)


class RangeError(ValueError):
    """The requested time range is missing, ambiguous, or unknown."""


def restaurant_today(now: datetime | None = None, timezone: str | None = None) -> date:
    """Today's date in the restaurant's timezone, which is how the backend buckets sales."""
    tz = ZoneInfo(timezone or os.environ.get("RESTROPILOT_TIMEZONE", DEFAULT_TIMEZONE))
    return (now or datetime.now(tz)).astimezone(tz).date()


def resolve_period(period: str, today: date) -> tuple[date, date]:
    """Inclusive (first_day, last_day) for a named period."""
    monday = today - timedelta(days=today.weekday())
    first_of_month = today.replace(day=1)
    last_of_previous_month = first_of_month - timedelta(days=1)
    ranges = {
        "today": (today, today),
        "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
        "this_week": (monday, today),
        "last_week": (monday - timedelta(days=7), monday - timedelta(days=1)),
        "last_7_days": (today - timedelta(days=6), today),
        "this_month": (first_of_month, today),
        "last_month": (last_of_previous_month.replace(day=1), last_of_previous_month),
    }
    if period not in ranges:
        raise RangeError(f"Unknown period {period!r}. Use one of: {', '.join(PERIODS)}.")
    return ranges[period]


def _refuse_future(first_day: str, today: date) -> None:
    """A range that starts after today has no sales yet; answering $0 would read as a fact.
    Unparseable dates are left to the backend's own check."""
    try:
        start = date.fromisoformat(first_day)
    except ValueError:
        return
    if start > today:
        raise RangeError(
            f"Those dates are after today ({today.isoformat()}), so no sales are recorded yet. "
            "Tell the manager that, and for expected business on future days use get_demand_forecast."
        )


def resolve_request(
    period: str | None, first_day: str | None, last_day: str | None, today: date
) -> tuple[str, str]:
    """Turn the tool's arguments into one inclusive YYYY-MM-DD range, or raise RangeError."""
    if period and (first_day or last_day):
        raise RangeError(
            "Call the tool again with either a period or first_day and last_day, not both."
        )
    if period:
        start, end = resolve_period(period, today)
        return start.isoformat(), end.isoformat()
    if first_day and last_day:
        _refuse_future(first_day, today)
        return first_day, last_day
    if first_day or last_day:
        raise RangeError(
            "Call the tool again with both first_day and last_day. "
            "For a single day, use the same date for both."
        )
    raise RangeError("Call the tool again with a period, or with first_day and last_day.")
