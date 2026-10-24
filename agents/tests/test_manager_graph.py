import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.manager_graph import (
    GENERIC_ERROR_EXPLANATION,
    OUT_OF_SCOPE_CODE_REPLY,
    explain_bare_error_code,
    is_code_request,
    refuse_code_reply,
    replace_json_reply,
)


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


STOCK_RESULT = ToolMessage(
    content=json.dumps({"items": [], "summary": "Rice: 5,000 grams; Tomato: 2,000 grams."}),
    name="get_stock_levels",
    tool_call_id="s1",
)


@pytest.mark.parametrize(
    "reply",
    ['[{"ingredient": "Rice", "quantity_on_hand": 5000.0}]', '  {"ingredient": "Rice"}  ', '```json\n[{"a": 1}]\n```'],
)
def test_json_reply_is_replaced_by_the_tool_summary(reply):
    assert replace_json_reply(AIMessage(content=reply), [STOCK_RESULT]) == "Rice: 5,000 grams; Tomato: 2,000 grams."


def test_prose_reply_is_left_alone():
    assert replace_json_reply(AIMessage(content="We have 5,000 grams of rice."), [STOCK_RESULT]) is None


def test_json_reply_without_a_tool_summary_is_left_alone():
    assert replace_json_reply(AIMessage(content='[{"a": 1}]'), [HumanMessage("q")]) is None


def test_text_that_only_starts_with_a_bracket_is_left_alone():
    assert replace_json_reply(AIMessage(content="[Note] Rice is at 5,000 grams."), [STOCK_RESULT]) is None


@pytest.mark.parametrize(
    "reply",
    [
        "Here's how:\n```python\ndef reverse(s):\n    return s[::-1]\n```",
        "Sure!\n```\nprint('hi')\n```\nThat prints hi.",
        "Use this:\n```js\nconsole.log(1)\n```",
    ],
)
def test_code_block_reply_is_replaced_by_the_scope_message(reply):
    assert refuse_code_reply(AIMessage(content=reply)) == OUT_OF_SCOPE_CODE_REPLY


def test_json_code_block_is_left_to_the_json_backstop():
    assert refuse_code_reply(AIMessage(content='```json\n{"a": 1}\n```')) is None


def test_reply_without_a_code_block_is_left_alone():
    assert refuse_code_reply(AIMessage(content="Sales were $27.00 on January 15, 2026.")) is None


def test_tool_call_with_code_like_text_is_never_rewritten():
    call = AIMessage(content="```python\nx = 1\n```", tool_calls=[{"name": "get_stock_levels", "args": {}, "id": "1"}])
    assert refuse_code_reply(call) is None


@pytest.mark.parametrize(
    "question",
    [
        "Write a Python program to reverse a string.",
        "Can you write a Python function that sorts a list?",
        "write me a script that prints our total sales",
        "Generate JavaScript code for a login form",
        "Create a SQL query for all orders",
    ],
)
def test_requests_to_write_code_are_detected(question):
    assert is_code_request(question)


@pytest.mark.parametrize(
    "question",
    [
        "What were sales on January 15, 2026?",
        "How much rice do we have?",
        "Hi!",
        "What can you help me with?",
        "Write down how much tomato we wasted last month",
    ],
)
def test_restaurant_questions_are_not_code_requests(question):
    assert not is_code_request(question)
