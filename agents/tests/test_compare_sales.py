import json
from datetime import date

import httpx
import pytest

from agents.tools.compare_tools import COMPARISONS, compare_sales, compare_sales_for, comparison_ranges

# Wednesday 2026-12-02
WED = date(2026, 12, 2)


@pytest.mark.parametrize(
    ("period", "current", "previous"),
    [
        ("today", ("2026-12-02", "2026-12-02"), ("2026-11-25", "2026-11-25")),
        ("yesterday", ("2026-12-01", "2026-12-01"), ("2026-11-24", "2026-11-24")),
        ("this_week", ("2026-11-30", "2026-12-02"), ("2026-11-23", "2026-11-25")),
        ("last_week", ("2026-11-23", "2026-11-29"), ("2026-11-16", "2026-11-22")),
        ("last_7_days", ("2026-11-26", "2026-12-02"), ("2026-11-19", "2026-11-25")),
        ("this_month", ("2026-12-01", "2026-12-02"), ("2026-11-01", "2026-11-02")),
        ("last_month", ("2026-11-01", "2026-11-30"), ("2026-10-01", "2026-10-31")),
    ],
)
def test_each_period_is_compared_like_for_like(period, current, previous):
    (cur_start, cur_end), (prev_start, prev_end) = comparison_ranges(period, WED)

    assert (cur_start.isoformat(), cur_end.isoformat()) == current
    assert (prev_start.isoformat(), prev_end.isoformat()) == previous


def test_this_month_clips_to_the_shorter_previous_month():
    # March 31 so far vs February: February has no 31st, so it ends on Feb 28.
    (_, _), (prev_start, prev_end) = comparison_ranges("this_month", date(2027, 3, 31))

    assert (prev_start, prev_end) == (date(2027, 2, 1), date(2027, 2, 28))


def test_last_month_in_january_compares_with_november():
    (cur, _), (prev_start, prev_end) = comparison_ranges("last_month", date(2027, 1, 10))

    assert cur == date(2026, 12, 1)
    assert (prev_start, prev_end) == (date(2026, 11, 1), date(2026, 11, 30))


def summary(start: str, end: str, orders: int, revenue: str) -> dict:
    return {
        "restaurant_id": 1, "currency": "USD", "timezone": "America/Los_Angeles",
        "start_date": start, "end_date": end, "completed_order_count": orders, "sales_revenue": revenue,
    }


def backend(responses: dict[tuple[str, str], dict | int], seen: list | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        key = (request.url.params["start_date"], request.url.params["end_date"])
        if seen is not None:
            seen.append(key)
        value = responses[key]
        if isinstance(value, int):
            return httpx.Response(value, json={"detail": "x"})
        return httpx.Response(200, json=value)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_comparison_computes_changes_in_code():
    client = backend({
        ("2026-11-30", "2026-12-02"): summary("2026-11-30", "2026-12-02", 12, "540.00"),
        ("2026-11-23", "2026-11-25"): summary("2026-11-23", "2026-11-25", 10, "480.00"),
    })

    result = compare_sales_for("this_week", today=WED, client=client)

    assert result["current"]["sales_revenue"] == "540.00"
    assert result["previous"]["sales_revenue"] == "480.00"
    assert result["order_count_change"] == 2
    assert result["revenue_change"] == "60.00"
    assert result["revenue_change_percent"] == "12.5"
    assert result["comparison"] == "this week so far (Nov 30 – Dec 2, 2026) vs the same days last week (Nov 23 – Nov 25, 2026)"


def test_drop_is_negative_and_rounded_to_one_decimal():
    client = backend({
        ("2026-12-01", "2026-12-01"): summary("2026-12-01", "2026-12-01", 3, "100.00"),
        ("2026-11-24", "2026-11-24"): summary("2026-11-24", "2026-11-24", 4, "300.00"),
    })

    result = compare_sales_for("yesterday", today=WED, client=client)

    assert result["order_count_change"] == -1
    assert result["revenue_change"] == "-200.00"
    assert result["revenue_change_percent"] == "-66.7"


def test_no_percent_when_the_previous_period_had_no_sales():
    client = backend({
        ("2026-12-01", "2026-12-01"): summary("2026-12-01", "2026-12-01", 1, "27.00"),
        ("2026-11-24", "2026-11-24"): summary("2026-11-24", "2026-11-24", 0, "0.00"),
    })

    result = compare_sales_for("yesterday", today=WED, client=client)

    assert result["revenue_change_percent"] is None
    assert "no sales" in result["summary"]


def test_summary_states_both_periods_and_the_change():
    client = backend({
        ("2026-11-30", "2026-12-02"): summary("2026-11-30", "2026-12-02", 12, "540.00"),
        ("2026-11-23", "2026-11-25"): summary("2026-11-23", "2026-11-25", 10, "480.00"),
    })

    text = compare_sales_for("this_week", today=WED, client=client)["summary"]

    assert "$540.00 from 12 orders" in text and "$480.00 from 10 orders" in text
    assert "up $60.00 (+12.5%)" in text


@pytest.mark.parametrize("failing", [("2026-11-30", "2026-12-02"), ("2026-11-23", "2026-11-25")])
def test_either_side_failing_returns_unavailable_and_no_numbers(failing):
    responses = {
        ("2026-11-30", "2026-12-02"): summary("2026-11-30", "2026-12-02", 12, "540.00"),
        ("2026-11-23", "2026-11-25"): summary("2026-11-23", "2026-11-25", 10, "480.00"),
    }
    responses[failing] = 503

    result = compare_sales_for("this_week", today=WED, client=backend(responses))

    assert result["error"] == "data_unavailable"
    assert "540" not in json.dumps(result)


def test_unknown_period_is_an_invalid_request():
    result = compare_sales_for("next_week", today=WED, client=backend({}))

    assert result["error"] == "invalid_request"


def test_tool_takes_only_a_period_from_the_known_list():
    schema = compare_sales.tool_call_schema.model_json_schema()

    assert list(schema["properties"]) == ["period"]
    assert sorted(schema["properties"]["period"]["enum"]) == sorted(COMPARISONS)
