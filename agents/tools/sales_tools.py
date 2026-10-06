import logging
import os
from datetime import date

import httpx
from langchain_core.tools import tool

from ..schemas.sales import SalesSummary
from .periods import Period, RangeError, resolve_request, restaurant_today

SALES_TOOL_NAMES = frozenset({"get_sales_for_period", "get_sales_for_dates"})

logger = logging.getLogger(__name__)

DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"
REQUEST_TIMEOUT_SECONDS = 10.0
INVALID_DATES_DETAIL = (
    "Dates must be real calendar dates formatted YYYY-MM-DD, with first_day "
    "on or before last_day, spanning at most 366 days."
)


def _api_base_url() -> str:
    return os.environ.get("RESTROPILOT_API_BASE_URL", DEFAULT_API_BASE_URL).rstrip("/")


def _restaurant_id() -> int:
    # Restaurant scope comes from configuration, never from the model.
    return int(os.environ.get("RESTROPILOT_RESTAURANT_ID", "1"))


def _unavailable(reason: str) -> dict:
    return {"error": "data_unavailable", "detail": f"Sales data is unavailable: {reason}."}


def _invalid_request(detail: str) -> dict:
    return {"error": "invalid_request", "detail": detail}


def _get(url: str, params: dict, client: httpx.Client | None) -> httpx.Response:
    if client is not None:
        return client.get(url, params=params)
    with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as default_client:
        return default_client.get(url, params=params)


def _check_status(response: httpx.Response) -> dict | None:
    """An error result for any non-200 response, else None."""
    if response.status_code == 200:
        return None
    logger.warning("Sales summary request returned HTTP %s", response.status_code)
    if response.status_code == 404:
        return _unavailable("the restaurant was not found")
    if response.status_code == 422:
        return _invalid_request(INVALID_DATES_DETAIL)
    return _unavailable(f"the sales service returned HTTP {response.status_code}")


def fetch_sales_summary(start_date: str, end_date: str, client: httpx.Client | None = None) -> dict:
    try:
        restaurant_id = _restaurant_id()
    except ValueError:
        logger.error("RESTROPILOT_RESTAURANT_ID is not an integer")
        return _unavailable("the agent's restaurant configuration is invalid")

    url = f"{_api_base_url()}/restaurants/{restaurant_id}/dashboard/summary"
    try:
        response = _get(url, {"start_date": start_date, "end_date": end_date}, client)
    except httpx.HTTPError as exc:
        logger.warning("Sales summary request failed (%s)", type(exc).__name__)
        return _unavailable("the sales service could not be reached")
    except (httpx.InvalidURL, ValueError) as exc:
        # Raised while building the request, e.g. a malformed URL or port in config.
        logger.error("RESTROPILOT_API_BASE_URL is not usable (%s)", type(exc).__name__)
        return _unavailable("the agent's backend configuration is invalid")

    error = _check_status(response)
    if error:
        return error

    try:
        summary = SalesSummary.model_validate(response.json())
    except ValueError as exc:
        logger.warning("Sales summary response was malformed (%s)", type(exc).__name__)
        return _unavailable("the sales service returned malformed data")

    requested = (restaurant_id, start_date, end_date)
    returned = (summary.restaurant_id, summary.start_date.isoformat(), summary.end_date.isoformat())
    if returned != requested:
        logger.warning("Sales summary response did not match the request")
        return _unavailable("the sales service returned data for a different request")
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
        return _invalid_request(str(exc))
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
