import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.manager_graph import GENERIC_ERROR_EXPLANATION, explain_bare_error_code


def tool_error(code: str, detail: str, call_id: str = "1") -> ToolMessage:
    return ToolMessage(
        content=json.dumps({"error": code, "detail": detail}),
        name="get_sales_for_period",
        tool_call_id=call_id,
    )


UNREACHABLE = "Sales data is unavailable: the sales service could not be reached."


@pytest.mark.parametrize("reply", ["data_unavailable", " data_unavailable. ", "`data_unavailable`", "DATA_UNAVAILABLE"])
def test_bare_error_code_reply_is_replaced_by_the_tool_detail(reply):
    history = [HumanMessage("sales yesterday?"), tool_error("data_unavailable", UNREACHABLE)]

    assert explain_bare_error_code(AIMessage(content=reply), history) == UNREACHABLE


def test_the_most_recent_matching_tool_error_is_used():
    history = [
        tool_error("data_unavailable", "Sales data is unavailable: old reason.", "1"),
        tool_error("data_unavailable", UNREACHABLE, "2"),
    ]

    assert explain_bare_error_code(AIMessage(content="data_unavailable"), history) == UNREACHABLE


def test_bare_code_without_a_matching_tool_error_gets_a_generic_explanation():
    history = [HumanMessage("sales?")]

    assert explain_bare_error_code(AIMessage(content="invalid_request"), history) == GENERIC_ERROR_EXPLANATION


@pytest.mark.parametrize(
    "reply",
    [
        "Sales data is unavailable because the service could not be reached.",
        "On January 15, 2026 there was 1 completed order totaling $27.00.",
        "",
    ],
)
def test_normal_replies_are_left_alone(reply):
    history = [tool_error("data_unavailable", UNREACHABLE)]

    assert explain_bare_error_code(AIMessage(content=reply), history) is None


def test_tool_calls_are_never_rewritten():
    call = AIMessage(
        content="data_unavailable",
        tool_calls=[{"name": "get_sales_for_period", "args": {"period": "yesterday"}, "id": "9"}],
    )

    assert explain_bare_error_code(call, [tool_error("data_unavailable", UNREACHABLE)]) is None
