"""compare_sales: one period against its like-for-like previous period.

All date math and arithmetic happen here, not in the model: the model picks a
period name, and gets back both ranges, both summaries and the change (orders,
revenue, percent). "This week so far" is compared with the same weekdays last
week, never with a whole week, so a Wednesday never looks like a 60% drop.
"""

import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, get_args

import httpx
from langchain_core.tools import tool

from ..formatting import format_date_range, format_money
from ..schemas.sales import SalesComparison, SalesSummary
from .backend import invalid_request
from .periods import RangeError, resolve_period, restaurant_today
from .sales_tools import fetch_sales_summary

Comparison = Literal["today", "yesterday", "this_week", "last_week", "last_7_days", "this_month", "last_month"]
COMPARISONS: tuple[str, ...] = get_args(Comparison)
WEEK = timedelta(days=7)
ONE_DECIMAL = Decimal("0.1")
LABELS = {
    "today": ("today", "the same day last week"),
    "yesterday": ("yesterday", "the same day last week"),
    "this_week": ("this week so far", "the same days last week"),
    "last_week": ("last week", "the week before"),
    "last_7_days": ("the last 7 days", "the 7 days before"),
    "this_month": ("this month so far", "the same days last month"),
    "last_month": ("last month", "the month before"),
}

Range = tuple[date, date]


def _previous_month(first: date, last_day: int) -> Range:
    """Days 1..last_day of the month before `first`, clipped to that month's length."""
    end_of_previous = first - timedelta(days=1)
    start = end_of_previous.replace(day=1)
    days_in_month = calendar.monthrange(start.year, start.month)[1]
    return start, start.replace(day=min(last_day, days_in_month))


def comparison_ranges(period: str, today: date) -> tuple[Range, Range]:
    """(current, previous) inclusive ranges for a comparison, or raise RangeError."""
    if period not in COMPARISONS:
        raise RangeError(f"Unknown period {period!r}. Use one of: {', '.join(COMPARISONS)}.")
    start, end = resolve_period(period, today)
    if period == "this_month":  # the same days of last month, so far vs so far
        return (start, end), _previous_month(start, end.day)
    if period == "last_month":  # a whole month vs the whole month before
        return (start, end), _previous_month(start, 31)
    return (start, end), (start - WEEK, end - WEEK)


def _percent(current: Decimal, previous: Decimal) -> Decimal | None:
    if previous == 0:
        return None
    return ((current - previous) / previous * 100).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


def _orders(count: int) -> str:
    return f"{count} order" + ("" if count == 1 else "s")


def _summary(labels: tuple[str, str], current: SalesSummary, previous: SalesSummary,
             change: Decimal, percent: Decimal | None) -> str:
    money = lambda amount: format_money(f"{amount:,.2f}", current.currency)  # noqa: E731
    lines = [
        f"{labels[0].capitalize()}: {money(current.sales_revenue)} from {_orders(current.completed_order_count)}.",
        f"{labels[1].capitalize()}: {money(previous.sales_revenue)} from {_orders(previous.completed_order_count)}.",
    ]
    order_change = current.completed_order_count - previous.completed_order_count
    orders_text = (
        f"{abs(order_change)} more {'order' if order_change == 1 else 'orders'}" if order_change > 0
        else f"{abs(order_change)} fewer {'order' if order_change == -1 else 'orders'}" if order_change < 0
        else "the same number of orders"
    )
    if previous.sales_revenue == 0:
        lines.append(f"The earlier period had no sales, so there is no percentage change; {orders_text}.")
    elif change == 0:
        lines.append(f"Revenue is unchanged; {orders_text}.")
    else:
        direction = "up" if change > 0 else "down"
        lines.append(f"Revenue is {direction} {money(abs(change))} ({percent:+}%); {orders_text}.")
    return " ".join(lines)


def compare_sales_for(period: str, today: date | None = None, client: httpx.Client | None = None) -> dict:
    try:
        (cur_start, cur_end), (prev_start, prev_end) = comparison_ranges(period, today or restaurant_today())
    except RangeError as exc:
        return invalid_request(str(exc))

    current = fetch_sales_summary(cur_start.isoformat(), cur_end.isoformat(), client)
    if "error" in current:
        return current
    previous = fetch_sales_summary(prev_start.isoformat(), prev_end.isoformat(), client)
    if "error" in previous:
        return previous

    now, before = SalesSummary.model_validate(current), SalesSummary.model_validate(previous)
    change = now.sales_revenue - before.sales_revenue
    percent = _percent(now.sales_revenue, before.sales_revenue)
    labels = LABELS[period]
    comparison = (
        f"{labels[0]} ({format_date_range(cur_start, cur_end)}) vs "
        f"{labels[1]} ({format_date_range(prev_start, prev_end)})"
    )
    return SalesComparison(
        period=period,
        comparison=comparison,
        current=now,
        previous=before,
        order_count_change=now.completed_order_count - before.completed_order_count,
        revenue_change=change,
        revenue_change_percent=percent,
        summary=_summary(labels, now, before, change, percent),
    ).model_dump(mode="json")


@tool(parse_docstring=True)
def compare_sales(period: Comparison) -> dict:
    """Compare the restaurant's sales for a period with the matching earlier period, with the change already calculated.

    Use this when the manager asks how sales compare, changed, grew or dropped, or for a briefing.

    Args:
        period: "today" or "yesterday" (vs the same weekday last week); "this_week" (Monday through today, vs the same days last week); "last_week" (vs the week before); "last_7_days" (vs the 7 days before); "this_month" (the 1st through today, vs the same days last month); "last_month" (vs the month before).
    """
    return compare_sales_for(period)
