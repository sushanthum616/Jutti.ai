"""Follow-up questions: the page sends the chat's recent turns, the agent continues them.

The server keeps no conversation state. Earlier turns arrive as plain question and
answer text (no tool results), so evidence and citations still come only from the
current run's tools.
"""

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.api import QUERY_PATH, STREAM_PATH, create_app
from agents.schemas.assistant import MAX_ANSWER_CHARS, MAX_HISTORY_TURNS
from agents.tests.test_api import FakeGraph
from agents.tests.test_streaming import FakeStreamingGraph, grounded_updates

EARLIER = [
    {"question": "How much rice do we have?", "answer": "You have 5,000 grams of rice."},
]
FOLLOW_UP = "How much of it did we waste last month?"


def kinds_and_text(messages) -> list[tuple[str, str]]:
    return [(type(m).__name__, m.content) for m in messages]


def test_query_puts_earlier_turns_before_the_new_question():
    graph = FakeGraph([AIMessage(content="ok")])

    with TestClient(create_app(graph=graph)) as client:
        client.post(QUERY_PATH, json={"question": FOLLOW_UP, "history": EARLIER})

    state, _ = graph.calls[0]
    assert kinds_and_text(state["messages"]) == [
        ("HumanMessage", "How much rice do we have?"),
        ("AIMessage", "You have 5,000 grams of rice."),
        ("HumanMessage", FOLLOW_UP),
    ]


def test_stream_puts_earlier_turns_before_the_new_question():
    graph = FakeStreamingGraph(grounded_updates())

    with TestClient(create_app(graph=graph)) as client:
        response = client.post(STREAM_PATH, json={"question": FOLLOW_UP, "history": EARLIER})

    assert response.status_code == 200
    state, _, _ = graph.calls[0]
    assert kinds_and_text(state["messages"])[-1] == ("HumanMessage", FOLLOW_UP)
    assert isinstance(state["messages"][1], AIMessage)


def test_earlier_turns_add_no_steps_and_no_evidence():
    # Only this run's tool results become steps and evidence cards.
    graph = FakeStreamingGraph(grounded_updates())

    with TestClient(create_app(graph=graph)) as client:
        lines = client.post(STREAM_PATH, json={"question": FOLLOW_UP, "history": EARLIER}).text

    events = [json.loads(line) for line in lines.splitlines() if line.strip()]
    steps = [e for e in events if e["type"] == "step_started"]
    answer = next(e for e in events if e["type"] == "answer")["response"]
    assert len(steps) == 1
    assert [item["value"] for item in answer["evidence"]] == ["1", "$27.00"]


def test_no_history_is_still_a_fresh_conversation():
    graph = FakeGraph([AIMessage(content="ok")])

    with TestClient(create_app(graph=graph)) as client:
        client.post(QUERY_PATH, json={"question": "Sales today?"})

    state, _ = graph.calls[0]
    assert kinds_and_text(state["messages"]) == [("HumanMessage", "Sales today?")]


def turn(question: str = "q", answer: str = "a") -> dict:
    return {"question": question, "answer": answer}


@pytest.mark.parametrize(
    "history",
    [
        [turn()] * (MAX_HISTORY_TURNS + 1),
        [turn(answer="x" * (MAX_ANSWER_CHARS + 1))],
        [turn(answer="")],
        [turn(question="  ")],
        [{"question": "q", "answer": "a", "evidence": []}],
        [{"question": "q"}],
    ],
    ids=["too-many-turns", "answer-too-long", "empty-answer", "blank-question", "extra-field", "missing-answer"],
)
def test_bad_history_is_rejected_before_the_agent_runs(history):
    graph = FakeGraph([AIMessage(content="ok")])

    with TestClient(create_app(graph=graph)) as client:
        response = client.post(QUERY_PATH, json={"question": "q", "history": history})

    assert response.status_code == 422
    assert graph.calls == []


def test_history_text_is_trimmed():
    graph = FakeGraph([AIMessage(content="ok")])

    with TestClient(create_app(graph=graph)) as client:
        client.post(QUERY_PATH, json={"question": "q", "history": [turn("  hi  ", "  hello  ")]})

    state, _ = graph.calls[0]
    assert [m.content for m in state["messages"][:2]] == ["hi", "hello"]


def test_policy_sources_count_only_the_current_question():
    # An earlier answer that cited sources must not add a Sources line now.
    from agents.manager_graph import cite_policy_sources

    history = [
        HumanMessage("What is our overtime policy?"),
        AIMessage("Overtime needs approval.\n\nSources: Staff Handbook › Overtime"),
        HumanMessage("Thanks, and sales today?"),
    ]
    reply = AIMessage("Sales today were $0.00.")

    assert cite_policy_sources(reply, history) is None
    assert not any(isinstance(m, ToolMessage) for m in history)
