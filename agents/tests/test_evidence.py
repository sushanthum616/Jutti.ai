import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.evidence import SALES_EVIDENCE_HREF, build_evidence, format_date_range


def sales_message(tool_call_id: str = "1", **overrides) -> ToolMessage:
    summary = {
        "restaurant_id": 1,
        "currency": "USD",
        "timezone": "America/Los_Angeles",
        "start_date": "2026-01-15",
        "end_date": "2026-01-15",
        "completed_order_count": 1,
        "sales_revenue": "27.00",
        **overrides,
    }
    return ToolMessage(
        content=json.dumps(summary), name="get_sales_summary", tool_call_id=tool_call_id
    )


def test_sales_result_becomes_order_count_and_revenue_evidence():
    evidence = build_evidence([HumanMessage("q"), sales_message(), AIMessage("a")])

    assert [item.model_dump() for item in evidence] == [
        {
            "tool": "get_sales_summary",
            "label": "Completed orders · Jan 15, 2026",
            "value": "1",
            "href": SALES_EVIDENCE_HREF,
        },
        {
            "tool": "get_sales_summary",
            "label": "Sales revenue · Jan 15, 2026",
            "value": "$27.00",
            "href": SALES_EVIDENCE_HREF,
        },
    ]


def test_non_usd_revenue_shows_the_currency_code():
    evidence = build_evidence([sales_message(currency="EUR", sales_revenue="12.50")])

    assert evidence[1].value == "12.50 EUR"


def test_error_results_produce_no_evidence():
    error = ToolMessage(
        content=json.dumps({"error": "data_unavailable", "detail": "Sales data is unavailable."}),
        name="get_sales_summary",
        tool_call_id="1",
    )

    assert build_evidence([error]) == []


def test_unparseable_tool_output_produces_no_evidence():
    garbage = ToolMessage(content="not json", name="get_sales_summary", tool_call_id="1")

    assert build_evidence([garbage]) == []


def test_repeated_identical_tool_results_are_listed_once():
    evidence = build_evidence([sales_message("1"), sales_message("2")])

    assert len(evidence) == 2


def test_different_ranges_are_each_listed():
    evidence = build_evidence(
        [sales_message("1"), sales_message("2", start_date="2026-01-16", end_date="2026-01-16")]
    )

    assert len(evidence) == 4


def test_format_date_range():
    from datetime import date

    assert format_date_range(date(2026, 1, 15), date(2026, 1, 15)) == "Jan 15, 2026"
    assert format_date_range(date(2026, 9, 1), date(2026, 9, 30)) == "Sep 1 – Sep 30, 2026"
    assert format_date_range(date(2025, 12, 29), date(2026, 1, 4)) == "Dec 29, 2025 – Jan 4, 2026"


def test_large_revenue_uses_thousands_separators():
    evidence = build_evidence([sales_message(sales_revenue="12345.60")])

    assert evidence[1].value == "$12,345.60"


def test_tool_results_without_a_name_produce_no_evidence():
    message = sales_message()
    message.name = None

    assert build_evidence([message]) == []


def test_only_successful_results_in_a_mixed_run_become_evidence():
    error = ToolMessage(
        content=json.dumps({"error": "invalid_request", "detail": "bad dates"}),
        name="get_sales_summary",
        tool_call_id="1",
    )

    evidence = build_evidence([error, sales_message("2")])

    assert [item.value for item in evidence] == ["1", "$27.00"]


def test_non_string_tool_content_produces_no_evidence():
    blocks = ToolMessage(content=[{"type": "text", "text": "x"}], name="get_sales_summary", tool_call_id="1")

    assert build_evidence([blocks]) == []
