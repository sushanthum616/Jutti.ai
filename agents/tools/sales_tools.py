import logging
from datetime import date

import httpx
from langchain_core.tools import tool
from pydantic import ValidationError

from ..schemas.sales import SalesSummary
from .backend import BackendFailure, get_json, invalid_request, restaurant_id, unavailable
from .periods import Period, RangeError, resolve_request, restaurant_today

SALES_TOOL_NAMES = frozenset({"get_sales_for_period", "get_sales_for_dates"})

logger = logging.getLogger(__name__)

DATA_NAME = "Sales data"
SERVICE = "sales service"
INVALID_DATES_DETAIL = (
    "Dates must be real calendar dates formatted YYYY-MM-DD, with first_day "
    "on or before last_day, spanning at most 366 days."
)


def fetch_sales_summary(start_date: str, end_date: str, client: httpx.Client | None = None) -> dict:
    try:
        scope = restaurant_id(DATA_NAME)
        body = get_json(
            f"/restaurants/{scope}/dashboard/summary",
            data_name=DATA_NAME,
            service=SERVICE,
            params={"start_date": start_date, "end_date": end_date},
            client=client,
            invalid_detail=INVALID_DATES_DETAIL,
        )
    except BackendFailure as failure:
        return failure.result

    try:
        summary = SalesSummary.model_validate(body)
    except ValidationError as exc:
        logger.warning("Sales summary response was malformed (%s)", type(exc).__name__)
        return unavailable(DATA_NAME, f"the {SERVICE} returned malformed data")

    requested = (scope, start_date, end_date)
    returned = (summary.restaurant_id, summary.start_date.isoformat(), summary.end_date.isoformat())
    if returned != requested:
        logger.warning("Sales summary response did not match the request")
        return unavailable(DATA_NAME, f"the {SERVICE} returned data for a different request")
    return summary.model_dump(mode="json")


def sales_summary_for(
    period: str | None = None,
    first_day: str | None = None,
    last_day: str | None = None,
    today: date | None = None,
    client: httpx.Client | None = None,
) -> dict:
    try:
        start, end = resolve_request(period, first_day, last_day, today or restaurant_today())
    except RangeError as exc:
        return invalid_request(str(exc))
    return fetch_sales_summary(start, end, client)


# Two tools instead of one with optional arguments: a small model mid-conversation
# sometimes sent a period AND explicit dates. With separate tools, that request
# cannot be expressed at all.

@tool(parse_docstring=True)
def get_sales_for_period(period: Period) -> dict:
    """Get the restaurant's completed-order count and total sales revenue for a relative time range.

    Use this for sales, revenue, or completed-order questions about a relative range
    such as today, yesterday, this week, the last 7 days, or last month. For specific
    calendar dates, use get_sales_for_dates instead.

    Args:
        period: "today"; "yesterday"; "this_week" (Monday through today); "last_week" (the previous Monday through Sunday); "last_7_days" (the 7 days ending today, including today); "this_month" (the 1st through today); "last_month" (the whole previous calendar month).
    """
    return sales_summary_for(period=period)


@tool(parse_docstring=True)
def get_sales_for_dates(first_day: str, last_day: str) -> dict:
    """Get the restaurant's completed-order count and total sales revenue for specific calendar dates.

    Use this for sales, revenue, or completed-order questions about specific dates,
    such as January 15, 2026 or March 1 to March 7. For relative ranges like
    yesterday or last month, use get_sales_for_period instead.

    Args:
        first_day: First day of the range, formatted YYYY-MM-DD.
        last_day: Last day of the range, formatted YYYY-MM-DD. This day is included; for a single day, use the same date as first_day.
    """
    return sales_summary_for(first_day=first_day, last_day=last_day)
