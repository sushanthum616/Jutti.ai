"""get_top_dishes: the best-selling dishes for a relative period, read-only.

The model picks only a period name; the dates are worked out in Python
(periods.py) and the restaurant comes from configuration. Numbers come from
the backend's demo item-sales report (docs/demo-item-sales-contract.md), which
exists only in the development app for the labelled takeaway demo. On any other
backend the tool says dish-level sales are unavailable instead of guessing.
"""

import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import httpx
from langchain_core.tools import tool
from pydantic import ValidationError

from ..formatting import format_date_range, format_money
from ..schemas.dishes import ItemSales, TopDish, TopDishes
from .backend import (
    BackendFailure,
    get_json,
    invalid_request,
    restaurant_id,
    unavailable,
)
from .periods import Period, RangeError, resolve_period, restaurant_today

logger = logging.getLogger(__name__)

DATA_NAME = "Dish sales"
SERVICE = "sales service"
TOP_N = 5
ONE_DECIMAL = Decimal("0.1")
# Only the backend's own detail texts count; any other 404 claims nothing extra.
NOT_FOUND = {
    "Restaurant not found.": "the restaurant was not found",
    # FastAPI's text for an unknown route: this backend has no demo item-sales report.
    "Not Found": "dish-level sales are only available in the development-data demo",
}


def _share(part: Decimal, total: Decimal) -> Decimal:
    if total <= 0:
        return Decimal("0.0")
    return (part * 100 / total).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


def _summary(result: ItemSales, period_text: str) -> str:
    if not result.items:
        return f"No dishes were sold in completed orders {period_text}."
    top = result.items[0]
    lines = [
        f"{i}. {d.name}: {d.units_sold} sold in {d.order_count} "
        f"order{'s' if d.order_count != 1 else ''}, {format_money(f'{d.sales_revenue:,.2f}', result.currency)}"
        for i, d in enumerate(result.items, start=1)
    ]
    return (
        f"Best seller {period_text}: {top.name} ({top.units_sold} sold). "
        f"Top {len(result.items)} of {result.items_sold} different dishes sold, by units: "
        + "; ".join(lines)
        + f". Total: {result.completed_order_count} completed orders, "
        f"{format_money(f'{result.sales_revenue:,.2f}', result.currency)}."
    )


def top_dishes_for(period: str | None, today: date | None = None,
                   client: httpx.Client | None = None) -> dict:
    try:
        start, end = resolve_period(period or "", today or restaurant_today())
    except RangeError as exc:
        return invalid_request(str(exc))

    try:
        scope = restaurant_id(DATA_NAME)
        body = get_json(
            f"/restaurants/{scope}/sales/items",
            data_name=DATA_NAME,
            service=SERVICE,
            params={"start_date": start.isoformat(), "end_date": end.isoformat(), "limit": TOP_N},
            client=client,
            not_found=NOT_FOUND,
        )
    except BackendFailure as failure:
        return failure.result

    try:
        result = ItemSales.model_validate(body)
    except ValidationError as exc:
        logger.warning("Item sales response was malformed (%s)", type(exc).__name__)
        return unavailable(DATA_NAME, f"the {SERVICE} returned malformed data")
    if (result.restaurant_id, result.start_date, result.end_date) != (scope, start, end):
        logger.warning("Item sales response did not match the request")
        return unavailable(DATA_NAME, f"the {SERVICE} returned data for a different request")

    period_text = format_date_range(start, end)
    return TopDishes(
        period=period_text,
        start_date=start,
        end_date=end,
        currency=result.currency,
        completed_order_count=result.completed_order_count,
        sales_revenue=result.sales_revenue,
        dishes_sold=result.items_sold,
        dishes=[
            TopDish(
                rank=rank,
                dish=d.name,
                units_sold=d.units_sold,
                orders=d.order_count,
                sales_revenue=d.sales_revenue,
                share_of_revenue_percent=_share(d.sales_revenue, result.sales_revenue),
            )
            for rank, d in enumerate(result.items, start=1)
        ],
        summary=_summary(result, period_text),
    ).model_dump(mode="json")


@tool(parse_docstring=True)
def get_top_dishes(period: Period) -> dict:
    """Get the restaurant's best-selling dishes (menu items) for a relative time range, ranked by units sold.

    Use this when the manager asks which dishes or menu items sold the most, the best sellers, the most popular dishes, or the top items.

    Args:
        period: "today"; "yesterday"; "this_week" (Monday through today); "last_week" (the previous Monday through Sunday); "last_7_days" (the 7 days ending today, including today); "this_month" (the 1st through today); "last_month" (the whole previous calendar month).
    """
    return top_dishes_for(period)
