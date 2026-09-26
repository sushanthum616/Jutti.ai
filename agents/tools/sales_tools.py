import os

import httpx
from langchain_core.tools import tool

from ..schemas.sales import SalesSummary


def _api_base_url() -> str:
    return os.environ.get("RESTROPILOT_API_BASE_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")


def _restaurant_id() -> int:
    # Restaurant scope comes from configuration, never from the model.
    return int(os.environ.get("RESTROPILOT_RESTAURANT_ID", "1"))


def _unavailable(reason: str) -> dict:
    return {"error": "data_unavailable", "detail": f"Sales data is unavailable: {reason}."}


def fetch_sales_summary(start_date: str, end_date: str, client: httpx.Client | None = None) -> dict:
    url = f"{_api_base_url()}/restaurants/{_restaurant_id()}/dashboard/summary"
    params = {"start_date": start_date, "end_date": end_date}
    try:
        if client is None:
            with httpx.Client(timeout=10.0) as default_client:
                response = default_client.get(url, params=params)
        else:
            response = client.get(url, params=params)
    except httpx.HTTPError:
        return _unavailable("the sales service could not be reached")

    if response.status_code == 404:
        return _unavailable("the restaurant was not found")
    if response.status_code == 422:
        return {
            "error": "invalid_request",
            "detail": (
                "Dates must be real calendar dates formatted YYYY-MM-DD, with start_date "
                "on or before end_date, spanning at most 366 days."
            ),
        }
    if response.status_code != 200:
        return _unavailable(f"the sales service returned HTTP {response.status_code}")

    try:
        summary = SalesSummary.model_validate(response.json())
    except ValueError:
        return _unavailable("the sales service returned malformed data")
    return summary.model_dump(mode="json")


@tool
def get_sales_summary(start_date: str, end_date: str) -> dict:
    """Get the restaurant's completed-order count and total sales revenue for an inclusive date range.

    Use this for any question about sales, revenue, or how many orders were completed.
    For a single day, pass the same date as start_date and end_date.

    Args:
        start_date: First day of the range, formatted YYYY-MM-DD.
        end_date: Last day of the range (inclusive), formatted YYYY-MM-DD.
    """
    return fetch_sales_summary(start_date, end_date)
