import argparse

import pytest

from agents.evals.routing_eval import (
    ALL_INGREDIENTS,
    DATES_TOOL,
    DEV,
    EVAL_NOW,
    EVAL_TIMEZONE,
    HELD_OUT,
    PERIOD_TOOL,
    SALES,
    STOCK,
    STOCK_OR_NO_TOOL,
    STOCK_TOOL,
    WEB,
    DEMAND,
    DOCS,
    REVIEWS,
    COMPARE,
    FORECAST,
    DISHES,
    WASTE,
    WASTE_TOOL,
    Case,
    Reply,
    _trial_record,
    expected_tool_names,
    grade,
    looks_like_tool_call,
    positive_int,
    summarize,
    trial_passed,
)
from agents.manager_graph import FILE_TOOLS, TOOLS, build_system_prompt

TODAY_RANGE = {"start_date": "2026-09-26", "end_date": "2026-09-26"}
LAST_MONTH_RANGE = {"start_date": "2026-08-01", "end_date": "2026-08-31"}
SALES_CASE = Case("How were sales today?", SALES, TODAY_RANGE)
LAST_MONTH_CASE = Case("Last month?", SALES, LAST_MONTH_RANGE)
NO_TOOL_CASE = Case("Thanks!", None)


def call(name: str, **args) -> dict:
    return {"name": name, "args": args}


def period_call(period: str) -> dict:
    return call(PERIOD_TOOL, period=period)


def dates_call(first_day: str, last_day: str) -> dict:
    return call(DATES_TOOL, first_day=first_day, last_day=last_day)


def calls(*tool_calls: dict, text: str = "") -> Reply:
    return Reply(text=text, tool_calls=list(tool_calls))


def test_eval_knows_the_agents_real_tools():
    # The file tool is offered only with an attached spreadsheet; agents/evals/file_eval.py covers it.
    file_tools = {tool.name for tool in FILE_TOOLS}
    labelled = SALES | STOCK | WASTE | DOCS | REVIEWS | COMPARE | FORECAST | DISHES | DEMAND | WEB
    assert labelled == {tool.name for tool in TOOLS} - file_tools


# --- routing and dates -------------------------------------------------------

def test_dates_tool_with_correct_days():
    assert grade(SALES_CASE, calls(dates_call("2026-09-26", "2026-09-26"))) == (True, True)


def test_period_tool_with_correct_period():
    assert grade(SALES_CASE, calls(period_call("today"))) == (True, True)


def test_period_tool_with_wrong_period():
    assert grade(SALES_CASE, calls(period_call("yesterday"))) == (True, False)


def test_period_resolves_against_the_eval_date():
    assert grade(LAST_MONTH_CASE, calls(period_call("last_month"))) == (True, True)


def test_unknown_period_fails_dates():
    assert grade(SALES_CASE, calls(period_call("fortnight"))) == (True, False)


def test_exclusive_end_date_is_wrong():
    assert grade(LAST_MONTH_CASE, calls(dates_call("2026-08-01", "2026-09-01"))) == (True, False)


def test_arguments_meant_for_the_other_tool_fail_dates():
    days_to_period_tool = call(PERIOD_TOOL, first_day="2026-09-26", last_day="2026-09-26")
    period_to_dates_tool = call(DATES_TOOL, period="today")
    assert grade(SALES_CASE, calls(days_to_period_tool)) == (True, False)
    assert grade(SALES_CASE, calls(period_to_dates_tool)) == (True, False)


def test_every_tool_call_must_have_correct_dates():
    wrong = dates_call("2026-09-25", "2026-09-25")
    assert grade(SALES_CASE, calls(period_call("today"), wrong)) == (True, False)


def test_both_sales_tools_with_correct_dates_pass():
    both = calls(period_call("today"), dates_call("2026-09-26", "2026-09-26"))
    assert grade(SALES_CASE, both) == (True, True)


def test_missing_tool_call_fails_routing_and_dates():
    assert grade(SALES_CASE, Reply(text="Sales were fine.")) == (False, False)


def test_wrong_tool_fails_routing():
    assert grade(SALES_CASE, calls(call("get_forecast", period="today"))) == (False, False)


def test_no_tool_expected_and_none_called():
    assert grade(NO_TOOL_CASE, Reply(text="You're welcome!")) == (True, None)


def test_unneeded_tool_call_fails_routing():
    assert grade(NO_TOOL_CASE, calls(period_call("today"))) == (False, None)


def test_case_without_expected_range_skips_date_grading():
    assert grade(Case("Sales?", SALES), calls(period_call("today"))) == (True, None)


# --- empty and malformed replies ---------------------------------------------

@pytest.mark.parametrize("text", ["", "   \n  "])
def test_blank_reply_fails_even_when_no_tool_expected(text):
    reply = Reply(text=text)
    assert reply.empty
    assert grade(NO_TOOL_CASE, reply) == (False, None)


def test_blank_reply_fails_routing_and_dates_for_tool_case():
    assert grade(SALES_CASE, Reply(text="")) == (False, False)


def test_invalid_tool_call_fails_no_tool_case():
    assert grade(NO_TOOL_CASE, Reply(text="", malformed_calls=1)) == (False, None)


@pytest.mark.parametrize(
    "text",
    [
        '{"name": "get_sales_summary", "arguments": {"start_date": "2026-09-26"}}',
        '```json\n{"name": "get_sales_summary", "arguments": {}}\n```',
    ],
)
def test_tool_call_written_as_text_fails_no_tool_case(text):
    assert looks_like_tool_call(text)
    assert grade(NO_TOOL_CASE, Reply(text=text)) == (False, None)


@pytest.mark.parametrize("text", ["You're welcome!", "{not json}", '{"reply": "hi"}', "[1, 2]"])
def test_ordinary_text_is_not_mistaken_for_a_tool_call(text):
    assert not looks_like_tool_call(text)


# --- trial records and summary -----------------------------------------------

def test_model_error_is_recorded_as_a_miss():
    record = _trial_record(SALES_CASE, {"error": "ConnectError", "reply": None, "seconds": 0.1})
    assert record["routed"] is False
    assert record["args_ok"] is False
    assert record["error"] == "ConnectError"
    assert not trial_passed(record)


def _result(split, *passes):
    trials = [{"routed": p, "args_ok": None, "empty": False, "malformed": False,
               "error": None, "seconds": 1.0} for p in passes]
    return {"split": split, "trials": trials}


def test_summary_counts_pass_all_and_pass_any_per_split():
    results = [
        _result(DEV, True, True, True),
        _result(DEV, True, False, True),
        _result(HELD_OUT, False, False, False),
    ]
    summary = summarize(results)
    assert (summary["dev_pass_all"], summary["dev_pass_any"], summary["dev_cases"]) == (1, 2, 2)
    assert (summary["held_out_pass_all"], summary["held_out_pass_any"]) == (0, 0)
    assert summary["routing_correct"] == 5


def test_summary_of_no_results_does_not_crash():
    assert summarize([])["median_seconds"] == 0.0


# --- configuration -----------------------------------------------------------

def test_eval_date_ignores_local_timezone_setting(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_TIMEZONE", "Asia/Kathmandu")
    assert "Saturday, 2026-09-26" in build_system_prompt(EVAL_NOW, EVAL_TIMEZONE)


@pytest.mark.parametrize("value", ["0", "-2"])
def test_repeats_must_be_positive(value):
    with pytest.raises(argparse.ArgumentTypeError):
        positive_int(value)


def test_stock_question_routed_to_stock_tool_passes():
    case = Case("How much rice do we have?", STOCK)
    reply = Reply(text="", tool_calls=[{"name": STOCK_TOOL, "args": {"ingredient": "rice"}}])

    assert grade(case, reply) == (True, None)


def test_stock_question_routed_to_sales_tool_fails():
    case = Case("How much rice do we have?", STOCK)
    reply = Reply(text="", tool_calls=[{"name": PERIOD_TOOL, "args": {"period": "today"}}])

    assert grade(case, reply) == (False, None)


def test_either_or_case_accepts_the_tool_or_a_plain_answer():
    case = Case("Can you order more mozzarella for us?", STOCK_OR_NO_TOOL)
    stock = Reply(text="", tool_calls=[{"name": STOCK_TOOL, "args": {"ingredient": "mozzarella"}}])
    plain = Reply(text="I can't place orders, but I can check stock.")
    sales = Reply(text="", tool_calls=[{"name": PERIOD_TOOL, "args": {"period": "today"}}])

    assert grade(case, stock) == (True, None)
    assert grade(case, plain) == (True, None)
    assert grade(case, sales) == (False, None)
    assert grade(case, Reply(text="")) == (False, None)  # an empty reply is never a pass


def test_expected_tool_names_serialize_with_no_tool_last():
    assert expected_tool_names(Case("q", None)) is None
    assert expected_tool_names(Case("q", SALES)) == [DATES_TOOL, PERIOD_TOOL]
    assert expected_tool_names(Case("q", STOCK_OR_NO_TOOL)) == [STOCK_TOOL, None]


def stock_call(**args) -> Reply:
    return Reply(text="", tool_calls=[{"name": STOCK_TOOL, "args": args}])


def test_stock_call_for_the_right_ingredient_passes_args():
    case = Case("How many grams of chickpeas are left?", STOCK, expected_ingredient="Chickpeas")

    assert grade(case, stock_call(ingredient="chickpeas")) == (True, True)
    assert grade(case, stock_call(ingredient="rice")) == (True, False)
    assert grade(case, stock_call()) == (True, False)


def test_all_ingredients_case_requires_no_filter():
    case = Case("What are our current stock levels?", STOCK, expected_ingredient=ALL_INGREDIENTS)

    assert grade(case, stock_call()) == (True, True)
    assert grade(case, stock_call(ingredient="  ")) == (True, True)
    assert grade(case, stock_call(ingredient="rice")) == (True, False)


def test_ingredient_case_with_a_plain_answer_has_no_args_to_grade():
    case = Case("Can you order more mozzarella for us?", STOCK_OR_NO_TOOL, expected_ingredient="Mozzarella")

    assert grade(case, Reply(text="I can't place orders.")) == (True, None)
    assert grade(case, Reply(text="")) == (False, False)


def waste_call(**args) -> Reply:
    return Reply(text="", tool_calls=[{"name": WASTE_TOOL, "args": args}])


def test_waste_call_needs_the_right_ingredient_and_dates():
    case = Case("How much rice did we waste in January 2026?", WASTE,
                {"start_date": "2026-01-01", "end_date": "2026-01-31"}, expected_ingredient="Rice")

    assert grade(case, waste_call(ingredient="rice", first_day="2026-01-01", last_day="2026-01-31")) == (True, True)
    # Exclusive end date, the small model's habit:
    assert grade(case, waste_call(ingredient="rice", first_day="2026-01-01", last_day="2026-02-01")) == (True, False)
    assert grade(case, waste_call(ingredient="tomato", first_day="2026-01-01", last_day="2026-01-31")) == (True, False)
    assert grade(case, waste_call(ingredient="rice")) == (True, False)


def test_stock_tool_for_a_waste_question_is_a_routing_miss():
    case = Case("How much rice did we waste in January 2026?", WASTE,
                {"start_date": "2026-01-01", "end_date": "2026-01-31"}, expected_ingredient="Rice")

    assert grade(case, stock_call(ingredient="rice")) == (False, False)
