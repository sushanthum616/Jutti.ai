import json
from datetime import date

import httpx
import pytest
from langchain_core.messages import ToolMessage

from agents.evidence import build_evidence
from agents.tools.dish_tools import get_top_dishes, top_dishes_for

TODAY = date(2026, 12, 5)  # a Saturday


def item_sales(start="2026-11-01", end="2026-11-30", **changes):
    body = {
        "restaurant_id": 1,
        "currency": "USD",
        "timezone": "America/Los_Angeles",
        "start_date": start,
        "end_date": end,
        "limit": 5,
        "completed_order_count": 448,
        "sales_revenue": "15033.00",
        "items_sold": 180,
        "items": [
            {"menu_item_id": 189, "name": "Plain Papadum", "units_sold": 300, "order_count": 140,
             "sales_revenue": "240.00"},
            {"menu_item_id": 50, "name": "Chicken Tikka Masala", "units_sold": 80, "order_count": 1,
             "sales_revenue": "716.00"},
        ],
    }
    body.update(changes)
    return body


def backend(status=200, body=None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append((request.url.path, dict(request.url.params)))
        if request.url.path.endswith("/restaurants/1/sales/items"):
            return httpx.Response(status, json=item_sales() if body is None else body)
        return httpx.Response(404, json={"detail": "Not Found"})

    return httpx.Client(transport=httpx.MockTransport(handler))


def run(period="last_month", **kwargs):
    return top_dishes_for(period, today=TODAY, client=backend(**kwargs))


def test_resolves_the_period_in_code_and_ranks_dishes_with_shares():
    seen = []
    result = run(seen=seen)

    assert seen == [("/api/v1/restaurants/1/sales/items",
                     {"start_date": "2026-11-01", "end_date": "2026-11-30", "limit": "5"})]
    assert [(d["rank"], d["dish"], d["units_sold"], d["share_of_revenue_percent"])
            for d in result["dishes"]] == [
        (1, "Plain Papadum", 300, "1.6"),
        (2, "Chicken Tikka Masala", 80, "4.8"),
    ]
    assert (result["period"], result["dishes_sold"], result["sales_revenue"]) == (
        "Nov 1 – Nov 30, 2026", 180, "15033.00")
    assert result["summary"] == (
        "Best seller Nov 1 – Nov 30, 2026: Plain Papadum (300 sold). Top 2 of 180 different dishes sold, "
        "by units: 1. Plain Papadum: 300 sold in 140 orders, $240.00; 2. Chicken Tikka Masala: "
        "80 sold in 1 order, $716.00. Total: 448 completed orders, $15,033.00."
    )


def test_no_sales_is_said_plainly():
    body = item_sales("2026-12-05", "2026-12-05", items=[], items_sold=0,
                      completed_order_count=0, sales_revenue="0.00")
    result = run("today", body=body)
    assert result["dishes"] == []
    assert result["summary"] == "No dishes were sold in completed orders Dec 5, 2026."


def test_unknown_period_is_an_invalid_request():
    assert run("last_year")["error"] == "invalid_request"


@pytest.mark.parametrize("status, body, reason", [
    (404, {"detail": "Not Found"}, "only available in the development-data demo"),
    (404, {"detail": "Restaurant not found."}, "the restaurant was not found"),
    (500, {"detail": "Unable to load item sales."}, "returned HTTP 500"),
    (200, {"unexpected": True}, "malformed"),
    (200, None, "different request"),  # default body is for last month, not today
])
def test_failures_are_explained_never_guessed(status, body, reason):
    result = run("today", status=status, body=body)
    assert result["error"] == "data_unavailable"
    assert reason in result["detail"]


def test_evidence_cards_come_from_the_result():
    message = ToolMessage(content=json.dumps(run()), name=get_top_dishes.name, tool_call_id="1")
    assert [(c.label, c.value, c.href) for c in build_evidence([message])] == [
        ("#1 Plain Papadum · Nov 1 – Nov 30, 2026 (140 orders)", "300 sold", "/dashboard/live"),
        ("#2 Chicken Tikka Masala · Nov 1 – Nov 30, 2026 (1 order)", "80 sold", "/dashboard/live"),
        ("Sales revenue · Nov 1 – Nov 30, 2026 (180 different dishes sold)", "$15,033.00", "/dashboard/live"),
    ]
