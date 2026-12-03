import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from agents.api import BUSY_DETAIL, STREAM_PATH, UNAVAILABLE_DETAIL, create_app, stream_question
from agents.manager_graph import EMPTY_RESPONSE_FALLBACK
from agents.streaming import ROLES, TOOL_ROLES, step_label, step_role, step_status

SALES_RESULT = {
    "restaurant_id": 1,
    "currency": "USD",
    "timezone": "America/Los_Angeles",
    "start_date": "2026-01-15",
    "end_date": "2026-01-15",
    "completed_order_count": 1,
    "sales_revenue": "27.00",
}


def sales_call(call_id: str = "1") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "get_sales_for_dates",
                "args": {"first_day": "2026-01-15", "last_day": "2026-01-15"},
                "id": call_id,
            }
        ],
    )


def sales_result(call_id: str = "1", content: dict = SALES_RESULT) -> ToolMessage:
    return ToolMessage(content=json.dumps(content), name="get_sales_for_dates", tool_call_id=call_id)


class FakeStreamingGraph:
    """Stands in for the compiled LangGraph's stream(stream_mode="updates")."""

    def __init__(self, updates=(), error: Exception | None = None, fail_after: int | None = None):
        self.updates = list(updates)
        self.error = error
        self.fail_after = fail_after
        self.calls = []

    def invoke(self, state, config=None):  # the non-streaming endpoint shares the app
        raise AssertionError("the stream endpoint must not call invoke")

    def stream(self, state, config=None, stream_mode=None):
        self.calls.append((state, config, stream_mode))
        if self.error and self.fail_after is None:
            raise self.error
        for count, update in enumerate(self.updates):
            if self.fail_after is not None and count == self.fail_after:
                raise self.error
            yield update


def grounded_updates() -> list[dict]:
    return [
        {"manager": {"messages": [sales_call()]}},
        {"tools": {"messages": [sales_result()]}},
        {"manager": {"messages": [AIMessage(content="On January 15, 2026 there was 1 order totaling $27.00.")]}},
    ]


def stream_events(graph, question: str = "Sales on Jan 15, 2026?") -> list[dict]:
    with TestClient(create_app(graph=graph)) as client:
        response = client.post(STREAM_PATH, json={"question": question})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/x-ndjson")
        return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_stream_reports_each_step_then_the_grounded_answer():
    events = stream_events(FakeStreamingGraph(grounded_updates()))

    assert [e["type"] for e in events] == ["run_started", "step_started", "step_finished", "answer"]
    run_id = events[0]["run_id"]
    assert all(e["run_id"] == run_id for e in events)
    assert events[1] == {
        "type": "step_started",
        "run_id": run_id,
        "step_id": "1",
        "tool": "get_sales_for_dates",
        "label": "Checking sales for Jan 15, 2026",
        "role": "analyst",
    }
    assert events[2]["step_id"] == "1" and events[2]["status"] == "done"
    answer = events[3]["response"]
    assert answer["run_id"] == run_id
    assert answer["answer"].startswith("On January 15, 2026")
    assert [(e["label"], e["value"]) for e in answer["evidence"]] == [
        ("Completed orders · Jan 15, 2026", "1"),
        ("Sales revenue · Jan 15, 2026", "$27.00"),
    ]


def test_stream_sends_the_question_once_with_the_recursion_limit():
    graph = FakeStreamingGraph(grounded_updates())

    stream_events(graph, "  Sales on Jan 15, 2026?  ")

    (state, config, mode), = graph.calls
    assert [m.content for m in state["messages"]] == ["Sales on Jan 15, 2026?"]
    assert config["recursion_limit"] > 0
    assert mode == "updates"


def test_parallel_tool_calls_each_get_their_own_step():
    two_calls = AIMessage(
        content="",
        tool_calls=[
            {"name": "get_sales_for_dates", "args": {"first_day": "2026-01-15", "last_day": "2026-01-15"}, "id": "a"},
            {"name": "get_stock_levels", "args": {"ingredient": "tomato"}, "id": "b"},
        ],
    )
    stock = ToolMessage(content=json.dumps({"error": "data_unavailable", "detail": "x"}),
                        name="get_stock_levels", tool_call_id="b")
    updates = [
        {"manager": {"messages": [two_calls]}},
        {"tools": {"messages": [sales_result("a"), stock]}},
        {"manager": {"messages": [AIMessage(content="Sales were $27.00; stock is unavailable.")]}},
    ]

    events = stream_events(FakeStreamingGraph(updates))

    started = [(e["step_id"], e["label"]) for e in events if e["type"] == "step_started"]
    finished = [(e["step_id"], e["status"]) for e in events if e["type"] == "step_finished"]
    assert started == [("a", "Checking sales for Jan 15, 2026"), ("b", "Checking tomato stock")]
    assert finished == [("a", "done"), ("b", "unavailable")]


def test_answer_without_tools_streams_no_steps():
    updates = [{"manager": {"messages": [AIMessage(content="Hello! I can help with sales and stock.")]}}]

    events = stream_events(FakeStreamingGraph(updates))

    assert [e["type"] for e in events] == ["run_started", "answer"]
    assert events[-1]["response"]["evidence"] == []


def test_blank_final_answer_becomes_the_fallback():
    updates = [{"manager": {"messages": [AIMessage(content="   ")]}}]

    events = stream_events(FakeStreamingGraph(updates))

    assert events[-1]["response"]["answer"] == EMPTY_RESPONSE_FALLBACK


@pytest.mark.parametrize("error", [RuntimeError("model down"), GraphRecursionError("loop")])
def test_failure_before_any_step_ends_with_an_error_event(error):
    events = stream_events(FakeStreamingGraph(error=error))

    assert [e["type"] for e in events] == ["run_started", "error"]
    assert events[-1]["detail"] == UNAVAILABLE_DETAIL


def test_failure_mid_run_keeps_earlier_steps_and_never_sends_an_answer():
    graph = FakeStreamingGraph(grounded_updates(), error=RuntimeError("model down"), fail_after=2)

    events = stream_events(graph)

    assert [e["type"] for e in events] == ["run_started", "step_started", "step_finished", "error"]


def test_error_event_never_leaks_internal_details():
    graph = FakeStreamingGraph(error=RuntimeError("secret connection string postgres://x"))

    events = stream_events(graph)

    assert "postgres" not in json.dumps(events)


def test_empty_question_is_rejected_before_streaming():
    with TestClient(create_app(graph=FakeStreamingGraph())) as client:
        response = client.post(STREAM_PATH, json={"question": "   "})

    assert response.status_code == 422


def test_busy_service_returns_429_before_streaming():
    with TestClient(create_app(graph=FakeStreamingGraph(grounded_updates()), max_concurrent_queries=0)) as client:
        response = client.post(STREAM_PATH, json={"question": "Sales?"})

    assert response.status_code == 429
    assert response.json()["detail"] == BUSY_DETAIL


def test_slot_is_released_after_each_stream():
    with TestClient(create_app(graph=FakeStreamingGraph(grounded_updates()), max_concurrent_queries=1)) as client:
        statuses = [client.post(STREAM_PATH, json={"question": "Sales?"}).status_code for _ in range(3)]

    assert statuses == [200, 200, 200]


def test_slot_is_released_after_a_failed_stream():
    graph = FakeStreamingGraph(error=RuntimeError("down"))
    with TestClient(create_app(graph=graph, max_concurrent_queries=1)) as client:
        statuses = [client.post(STREAM_PATH, json={"question": "Sales?"}).status_code for _ in range(2)]

    assert statuses == [200, 200]


def test_client_disconnect_mid_stream_still_releases_the_slot():
    released = []
    lines = stream_question(FakeStreamingGraph(grounded_updates()), "Sales?", "run-1", lambda: released.append(1))

    next(lines)  # run_started has been sent
    next(lines)  # step_started has been sent
    lines.close()  # the browser went away

    assert released == [1]


def test_stream_that_finishes_releases_the_slot_exactly_once():
    released = []

    list(stream_question(FakeStreamingGraph(grounded_updates()), "Sales?", "run-1", lambda: released.append(1)))

    assert released == [1]


@pytest.mark.parametrize(
    ("name", "args", "label"),
    [
        ("get_sales_for_period", {"period": "last_month"}, "Checking sales for last month"),
        ("get_sales_for_period", {"period": "last_7_days"}, "Checking sales for the last 7 days"),
        ("get_sales_for_dates", {"first_day": "2026-09-01", "last_day": "2026-09-30"},
         "Checking sales for Sep 1 – Sep 30, 2026"),
        ("get_sales_for_dates", {"first_day": "soon", "last_day": "later"}, "Checking sales for the requested dates"),
        ("get_stock_levels", {}, "Checking all stock levels"),
        ("get_stock_levels", {"ingredient": "Rice"}, "Checking Rice stock"),
        ("get_ingredient_waste", {"ingredient": "rice", "first_day": "2026-10-01", "last_day": "2026-10-31"},
         "Checking rice waste for Oct 1 – Oct 31, 2026"),
        ("search_restaurant_docs", {"query": "overtime"}, "Searching policy documents"),
        ("load_skill", {"name": "review-watch"}, "Loading the review-watch skill"),
        ("get_reviews", {}, "Reading reviews from the last 7 days"),
        ("get_reviews", {"days": 30, "max_rating": 3}, "Reading 3-star-or-lower reviews from the last 30 days"),
        ("get_reviews", {"days": 1}, "Reading reviews from today"),
        ("something_new", {}, "Looking up restaurant data"),
    ],
)
def test_step_labels_are_written_in_code_from_tool_and_args(name, args, label):
    assert step_label(name, args) == label


def test_step_label_shortens_long_model_supplied_text():
    label = step_label("get_stock_levels", {"ingredient": "x" * 500})

    assert len(label) <= 80


@pytest.mark.parametrize(
    ("content", "status"),
    [
        (json.dumps(SALES_RESULT), "done"),
        (json.dumps({"error": "data_unavailable", "detail": "x"}), "unavailable"),
        (json.dumps({"error": "invalid_request", "detail": "x"}), "invalid_request"),
        ("not json", "done"),
    ],
)
def test_step_status_reflects_the_tool_result(content, status):
    assert step_status(ToolMessage(content=content, tool_call_id="1")) == status


@pytest.mark.parametrize(
    ("args", "label"),
    [
        ({"period": "this_week"}, "Comparing sales: this week so far vs the same days last week"),
        ({"period": "yesterday"}, "Comparing sales: yesterday vs the same day last week"),
        ({"period": "nonsense"}, "Comparing sales"),
    ],
)
def test_compare_sales_labels(args, label):
    assert step_label("compare_sales", args) == label


# --- specialist roles: written in code from the tool name, never by the model ----


@pytest.mark.parametrize(
    ("tool", "role"),
    [
        ("get_sales_for_period", "analyst"),
        ("compare_sales", "analyst"),
        ("get_demand_forecast", "analyst"),
        ("analyze_file", "analyst"),
        ("get_stock_levels", "inventory"),
        ("check_forecast_shortages", "inventory"),
        ("web_search", "inventory"),
        ("search_restaurant_docs", "orchestrator"),
        ("load_skill", "orchestrator"),
        ("get_reviews", "orchestrator"),
    ],
)
def test_each_tool_belongs_to_one_specialist(tool, role):
    assert step_role(tool) == role


def test_every_registered_tool_has_a_role():
    from agents.manager_graph import BASE_TOOLS, FILE_TOOLS, SKILL_ONLY_TOOLS

    names = {t.name for t in [*BASE_TOOLS, *SKILL_ONLY_TOOLS, *FILE_TOOLS]}
    assert names <= set(TOOL_ROLES)
    assert set(TOOL_ROLES.values()) == set(ROLES)


def test_an_unknown_tool_is_shown_as_the_orchestrator():
    assert step_role("made_up_tool") == "orchestrator"
