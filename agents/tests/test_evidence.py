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

    assert all(item.href == "/dashboard/live" for item in evidence)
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


def stock_message(tool_call_id: str = "s1", items=None, **overrides) -> ToolMessage:
    levels = {
        "restaurant_id": 1,
        "ingredient_filter": None,
        "items": items
        if items is not None
        else [
            {"ingredient": "Rice", "unit": "grams", "quantity_on_hand": "5000.0000",
             "updated_at": "2026-01-15T18:00:00Z", "active": True},
            {"ingredient": "Tomato", "unit": "grams", "quantity_on_hand": "2.5000",
             "updated_at": "2026-01-15T18:00:00Z", "active": False},
        ],
        "without_balance": ["Basil"],
        "note": None,
        **overrides,
    }
    return ToolMessage(content=json.dumps(levels), name="get_stock_levels", tool_call_id=tool_call_id)


def test_stock_result_becomes_one_card_per_ingredient():
    evidence = build_evidence([stock_message()])

    assert [(item.label, item.value) for item in evidence] == [
        ("Rice · on hand", "5,000 grams"),
        ("Basil · on hand", "No saved balance"),
        ("Tomato · on hand (inactive)", "2.5 grams"),
    ]
    # Live saved stock, not the illustrative /inventory demo page.
    assert {(item.tool, item.href) for item in evidence} == {("get_stock_levels", "/inventory/live")}


def test_zero_stock_is_shown_as_zero():
    zero = [{"ingredient": "Rice", "unit": "grams", "quantity_on_hand": "0.0000",
             "updated_at": "2026-01-15T18:00:00Z", "active": True}]

    assert build_evidence([stock_message(items=zero)])[0].value == "0 grams"


def test_stock_cards_are_capped():
    from agents.evidence import MAX_STOCK_EVIDENCE

    many = [
        {"ingredient": f"Item {n}", "unit": "kg", "quantity_on_hand": "1.0000",
         "updated_at": "2026-01-15T18:00:00Z", "active": True}
        for n in range(MAX_STOCK_EVIDENCE + 5)
    ]

    evidence = build_evidence([stock_message(items=many, without_balance=[])])

    assert len(evidence) == MAX_STOCK_EVIDENCE
    assert (evidence[-1].label, evidence[-1].value) == ("More ingredients", "6 not shown")


def test_sales_and_stock_evidence_appear_in_call_order():
    evidence = build_evidence([stock_message(), sales_message()])

    assert [item.tool for item in evidence] == ["get_stock_levels"] * 3 + ["get_sales_summary"] * 2


def test_same_named_ingredients_in_one_result_keep_separate_cards():
    twins = [
        {"ingredient": "Rice", "unit": "grams", "quantity_on_hand": "1.0000",
         "updated_at": "2026-01-15T18:00:00Z", "active": True},
        {"ingredient": "Rice", "unit": "grams", "quantity_on_hand": "1.0000",
         "updated_at": "2026-01-15T18:00:00Z", "active": True},
    ]

    assert len(build_evidence([stock_message(items=twins, without_balance=[])])) == 2


def test_the_same_result_fetched_twice_is_listed_once():
    assert len(build_evidence([stock_message("a"), stock_message("b")])) == 3


# --- Waste evidence -----------------------------------------------------------


def waste_message(report) -> ToolMessage:
    from agents.tests.test_waste_tools import backend
    from agents.tools.waste_tools import waste_report_for

    result = waste_report_for("rice", "2026-01-01", "2026-01-31", client=backend(report))
    return ToolMessage(content=json.dumps(result), name="get_ingredient_waste", tool_call_id="w1")


def cards(evidence) -> list[tuple[str, str]]:
    return [(item.label, item.value) for item in evidence]


def test_recorded_waste_becomes_gross_entries_and_ledger_cards():
    from agents.evidence import STOCK_EVIDENCE_HREF
    from agents.tests.test_waste_tools import RECORDED

    evidence = build_evidence([waste_message(RECORDED)])

    assert cards(evidence) == [
        ("Rice · gross recorded waste (before corrections) · Jan 1 – Jan 31, 2026", "135.25 grams"),
        ("Rice · original waste entries · Jan 1 – Jan 31, 2026", "2 (1 reversed in current records)"),
        ("Rice · stock ledger", "Matches saved stock"),
    ]
    # Waste has no page of its own yet; it opens the same inventory page as stock.
    assert {(item.tool, item.href) for item in evidence} == {("get_ingredient_waste", STOCK_EVIDENCE_HREF)}


def test_waste_without_a_ledger_is_not_available_never_zero():
    from agents.tests.test_waste_tools import NO_LEDGER

    assert cards(build_evidence([waste_message(NO_LEDGER)])) == [
        ("Rice · gross recorded waste (before corrections) · Jan 1 – Jan 31, 2026",
         "Not available (no stock ledger)"),
        ("Rice · stock ledger", "Not set up (saved balance only)"),
    ]


def test_waste_ledger_card_shows_a_discrepancy_and_a_real_zero():
    from agents.tests.test_waste_tools import DISCREPANCY, NO_WASTE

    assert cards(build_evidence([waste_message(DISCREPANCY)]))[-1] == (
        "Rice · stock ledger", "Differs from saved stock by 10.01 grams"
    )
    assert cards(build_evidence([waste_message(NO_WASTE)]))[:2] == [
        ("Rice · gross recorded waste (before corrections) · Jan 1 – Jan 31, 2026", "0 grams"),
        ("Rice · original waste entries · Jan 1 – Jan 31, 2026", "0"),
    ]


def test_waste_error_results_produce_no_evidence():
    error = ToolMessage(
        content=json.dumps({"error": "data_unavailable", "detail": "x"}),
        name="get_ingredient_waste",
        tool_call_id="w1",
    )

    assert build_evidence([error]) == []


def comparison_result() -> dict:
    def side(start, end, orders, revenue):
        return {"restaurant_id": 1, "currency": "USD", "timezone": "America/Los_Angeles",
                "start_date": start, "end_date": end, "completed_order_count": orders, "sales_revenue": revenue}

    return {
        "period": "this_week",
        "comparison": "this week so far (Nov 30 – Dec 2, 2026) vs the same days last week (Nov 23 – Nov 25, 2026)",
        "current": side("2026-11-30", "2026-12-02", 12, "540.00"),
        "previous": side("2026-11-23", "2026-11-25", 10, "480.00"),
        "order_count_change": 2,
        "revenue_change": "60.00",
        "revenue_change_percent": "12.5",
        "summary": "x",
    }


def test_comparison_becomes_both_revenues_and_the_change():
    message = ToolMessage(content=json.dumps(comparison_result()), name="compare_sales", tool_call_id="c1")

    cards = build_evidence([message])

    assert [(c.label, c.value) for c in cards] == [
        ("Sales revenue · Nov 30 – Dec 2, 2026", "$540.00"),
        ("Sales revenue · Nov 23 – Nov 25, 2026", "$480.00"),
        ("Revenue change · Nov 30 – Dec 2, 2026", "+$60.00 (+12.5%)"),
    ]
    assert all(c.href == SALES_EVIDENCE_HREF and c.tool == "compare_sales" for c in cards)


def test_two_comparisons_give_distinct_change_cards():
    # The daily briefing compares yesterday AND this week: two change cards that
    # must say which period they belong to (and not share one label).
    yesterday = {**comparison_result(), "current": {**comparison_result()["current"], "start_date": "2026-12-01", "end_date": "2026-12-01"}}
    messages = [ToolMessage(content=json.dumps(r), name="compare_sales", tool_call_id=f"c{i}")
                for i, r in enumerate([yesterday, comparison_result()])]

    labels = [c.label for c in build_evidence(messages) if c.label.startswith("Revenue change")]

    assert labels == ["Revenue change · Dec 1, 2026", "Revenue change · Nov 30 – Dec 2, 2026"]


def test_comparison_without_a_percentage_shows_the_amount_only():
    result = {**comparison_result(), "revenue_change": "-27.00", "revenue_change_percent": None}
    message = ToolMessage(content=json.dumps(result), name="compare_sales", tool_call_id="c1")

    assert build_evidence([message])[-1].value == "-$27.00"
