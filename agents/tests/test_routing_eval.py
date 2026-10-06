import argparse

import pytest

from agents.evals.routing_eval import (
    DATES_TOOL,
    DEV,
    EVAL_NOW,
    EVAL_TIMEZONE,
    HELD_OUT,
    PERIOD_TOOL,
    SALES,
    Case,
    Reply,
    _trial_record,
    grade,
    looks_like_tool_call,
    positive_int,
    summarize,
    trial_passed,
)
from agents.manager_graph import TOOLS, build_system_prompt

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


def test_eval_knows_the_agents_real_sales_tools():
    assert SALES == {tool.name for tool in TOOLS}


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
