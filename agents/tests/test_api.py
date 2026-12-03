import json
from datetime import datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError

import agents.api as api_module
from agents.api import (
    BUSY_DETAIL,
    QUERY_PATH,
    RECURSION_LIMIT,
    answer_text,
    create_app,
    parse_allowed_origins,
)
from agents.manager_graph import EMPTY_RESPONSE_FALLBACK

SALES_RESULT = {
    "restaurant_id": 1,
    "currency": "USD",
    "timezone": "America/Los_Angeles",
    "start_date": "2026-01-15",
    "end_date": "2026-01-15",
    "completed_order_count": 1,
    "sales_revenue": "27.00",
}

STOCK_RESULT = {
    "restaurant_id": 1,
    "ingredient_filter": "rice",
    "items": [
        {"ingredient": "Rice", "unit": "grams", "quantity_on_hand": "5000.0000",
         "updated_at": "2026-01-15T18:00:00Z", "active": True},
    ],
    "without_balance": [],
    "note": None,
}


class FakeGraph:
    """Stands in for the compiled LangGraph: records input, returns canned messages."""

    def __init__(self, messages=None, error: Exception | None = None):
        self.messages = messages or []
        self.error = error
        self.calls = []

    def invoke(self, state, config=None):
        self.calls.append((state, config))
        if self.error:
            raise self.error
        return {"messages": [*state["messages"], *self.messages]}


def client_for(graph: FakeGraph, origins=()) -> TestClient:
    return TestClient(create_app(graph=graph, allowed_origins=list(origins)))


def grounded_answer() -> list:
    return [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_sales_summary",
                    "args": {"start_date": "2026-01-15", "end_date": "2026-01-15"},
                    "id": "1",
                }
            ],
        ),
        ToolMessage(content=json.dumps(SALES_RESULT), name="get_sales_summary", tool_call_id="1"),
        AIMessage(content="On January 15, 2026 there was 1 completed order totaling $27.00."),
    ]


def test_query_returns_answer_and_evidence_from_tool_results():
    graph = FakeGraph(grounded_answer())

    with client_for(graph) as client:
        response = client.post(QUERY_PATH, json={"question": "Sales on Jan 15, 2026?"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"run_id", "answer", "generated_at", "evidence", "recommendation", "answered_by", "products"}
    assert body["answer"] == "On January 15, 2026 there was 1 completed order totaling $27.00."
    assert [item["value"] for item in body["evidence"]] == ["1", "$27.00"]
    assert body["recommendation"] is None
    UUID(body["run_id"])
    assert datetime.fromisoformat(body["generated_at"]).tzinfo is not None


def test_query_says_which_model_answered():
    cloud = AIMessage("Sales were $27.00.",
                      response_metadata={"answered_by": {"location": "cloud", "model": "gpt-cloud"}})
    with client_for(FakeGraph([cloud])) as client:
        body = client.post(QUERY_PATH, json={"question": "Sales?"}).json()
    assert body["answered_by"] == {"location": "cloud", "model": "gpt-cloud", "reason": None}


def test_query_without_a_model_reply_has_no_answered_by():
    with client_for(FakeGraph(grounded_answer())) as client:  # untagged fake replies
        body = client.post(QUERY_PATH, json={"question": "Sales?"}).json()
    assert body["answered_by"] is None


def test_each_query_starts_a_fresh_conversation():
    graph = FakeGraph([AIMessage(content="Hello.")])

    with client_for(graph) as client:
        client.post(QUERY_PATH, json={"question": "first"})
        client.post(QUERY_PATH, json={"question": "second"})

    second_state, _ = graph.calls[1]
    assert [m.content for m in second_state["messages"]] == ["second"]


def test_tool_loops_are_bounded():
    graph = FakeGraph([AIMessage(content="ok")])

    with client_for(graph) as client:
        client.post(QUERY_PATH, json={"question": "q"})

    _, config = graph.calls[0]
    assert config["recursion_limit"] == RECURSION_LIMIT


def test_answer_without_tools_has_empty_evidence():
    graph = FakeGraph([AIMessage(content="I can only help with restaurant data.")])

    with client_for(graph) as client:
        body = client.post(QUERY_PATH, json={"question": "Tell me a joke"}).json()

    assert body["evidence"] == []


def test_question_is_trimmed_before_reaching_the_agent():
    graph = FakeGraph([AIMessage(content="ok")])

    with client_for(graph) as client:
        client.post(QUERY_PATH, json={"question": "  sales today?  "})

    state, _ = graph.calls[0]
    assert state["messages"][0].content == "sales today?"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 2001},
        {"question": "ok", "restaurant_id": 2},
    ],
)
def test_invalid_requests_are_rejected_before_the_agent_runs(payload):
    graph = FakeGraph([AIMessage(content="ok")])

    with client_for(graph) as client:
        response = client.post(QUERY_PATH, json=payload)

    assert response.status_code == 422
    assert graph.calls == []


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (ConnectionError("ollama down"), "The assistant is unavailable right now. Please try again."),
        (GraphRecursionError("too many steps"), "That question needed too many lookups at once. Try one item "
         "or a shorter period, for example: How much rice did we waste this month?"),
    ],
)
def test_agent_failures_return_503_without_internal_details(error, detail):
    graph = FakeGraph(error=error)

    with client_for(graph) as client:
        response = client.post(QUERY_PATH, json={"question": "q"})

    assert response.status_code == 503
    assert response.json() == {"detail": detail}


def test_cors_allows_only_configured_origins():
    graph = FakeGraph([AIMessage(content="ok")])
    allowed = "http://localhost:5173"

    with client_for(graph, origins=[allowed]) as client:
        ok = client.options(
            QUERY_PATH,
            headers={"Origin": allowed, "Access-Control-Request-Method": "POST"},
        )
        blocked = client.options(
            QUERY_PATH,
            headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
        )

    assert ok.headers.get("access-control-allow-origin") == allowed
    assert "access-control-allow-origin" not in blocked.headers


def test_parse_allowed_origins():
    assert parse_allowed_origins(None) == []
    assert parse_allowed_origins("[]") == []
    assert parse_allowed_origins('["http://localhost:5173/"]') == ["http://localhost:5173"]
    for bad in [
        '["*"]',
        "not json",
        '"http://localhost:5173"',
        "[1]",
        '["null"]',
        '["ftp://localhost:5173"]',
        '["http://localhost:5173/app"]',
        '["http://user:pass@localhost:5173"]',
    ]:
        with pytest.raises(ValueError):
            parse_allowed_origins(bad)


def test_concurrent_query_limit_returns_429():
    graph = FakeGraph([AIMessage(content="ok")])

    with TestClient(create_app(graph=graph, max_concurrent_queries=1)) as client:
        slots = client.app.state.query_slots
        slots.acquire()  # simulate a question already being answered
        try:
            busy = client.post(QUERY_PATH, json={"question": "q"})
        finally:
            slots.release()
        after = client.post(QUERY_PATH, json={"question": "q"})

    assert busy.status_code == 429
    assert busy.json() == {"detail": BUSY_DETAIL}
    assert after.status_code == 200


def test_failed_query_releases_its_slot():
    graph = FakeGraph(error=ConnectionError("down"))

    with TestClient(create_app(graph=graph, max_concurrent_queries=1)) as client:
        statuses = [client.post(QUERY_PATH, json={"question": "q"}).status_code for _ in range(3)]

    assert statuses == [503, 503, 503]


def test_app_builds_the_real_graph_when_none_is_injected(monkeypatch):
    real = FakeGraph([AIMessage(content="from the real graph")])
    monkeypatch.setattr(api_module, "build_manager_graph", lambda: real)

    with TestClient(create_app()) as client:
        body = client.post(QUERY_PATH, json={"question": "q"}).json()

    assert body["answer"] == "from the real graph"


def test_response_evidence_hrefs_match_the_frontend_contract():
    import re

    # frontend/src/types/contracts.ts internalHref
    internal_href = re.compile(
        r"^/(?:inventory|finance|forecast|menu|orders|dashboard/live|inventory/live)?(?:\?[^#]*)?$"
    )
    # One sales and one stock result, so every evidence href is checked.
    stock = ToolMessage(content=json.dumps(STOCK_RESULT), name="get_stock_levels", tool_call_id="2")
    graph = FakeGraph([*grounded_answer(), stock])

    with client_for(graph) as client:
        body = client.post(QUERY_PATH, json={"question": "q"}).json()

    assert {item["tool"] for item in body["evidence"]} == {"get_sales_summary", "get_stock_levels"}
    assert all(internal_href.match(item["href"]) for item in body["evidence"])


@pytest.mark.parametrize(
    "messages, expected",
    [
        ([AIMessage(content="  Sales were $27.00.  ")], "Sales were $27.00."),
        ([AIMessage(content=[{"type": "text", "text": "Hi "}, {"type": "text", "text": "there"}])], "Hi there"),
        ([AIMessage(content="")], EMPTY_RESPONSE_FALLBACK),
        ([AIMessage(content="   ")], EMPTY_RESPONSE_FALLBACK),
        ([ToolMessage(content="{}", name="get_sales_summary", tool_call_id="1")], EMPTY_RESPONSE_FALLBACK),
        ([], EMPTY_RESPONSE_FALLBACK),
    ],
)
def test_answer_text_never_returns_raw_objects_or_blanks(messages, expected):
    assert answer_text(messages) == expected


def test_recursion_limit_fits_the_longest_skill_run():
    # supplier-check, pages read one at a time: load_skill, get_stock_levels,
    # web_search, fetch_page, fetch_page, a refused 3rd fetch_page.
    longest_skill_rounds = 6
    steps_needed = 2 * longest_skill_rounds + 1  # manager + tools per round, then the answer

    assert steps_needed <= RECURSION_LIMIT
