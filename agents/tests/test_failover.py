"""Local-first model calls with a cloud fallback (agents/llm/failover.py). No network."""

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from ollama import ResponseError

from agents.llm.failover import ANSWERED_BY, COOLDOWN_SECONDS, ModelFailover, answered_by


class FakeModel:
    """Replies with `reply`, or raises `error`; records every call."""

    def __init__(self, name: str, reply: str = "ok", error: Exception | None = None, attr: str = "model"):
        setattr(self, attr, name)
        self.reply, self.error = reply, error
        self.calls = 0
        self.bound: list[list] = []

    def bind_tools(self, tools):
        self.bound.append(tools)
        return self

    def invoke(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return AIMessage(content=self.reply)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


DOWN = httpx.ConnectError("refused")
QUESTION = [HumanMessage("Sales last week?")]


def test_the_local_model_answers_when_it_is_up():
    local, cloud = FakeModel("qwen3.5:9b", "local answer"), FakeModel("gpt-cloud", attr="model_name")
    response = ModelFailover(local, cloud).invoke(QUESTION, ["tool"])

    assert response.content == "local answer"
    assert response.response_metadata[ANSWERED_BY] == {"location": "local", "model": "qwen3.5:9b"}
    assert (local.bound, cloud.calls) == ([["tool"]], 0)


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("refused"),
        httpx.ConnectTimeout("unreachable"),
        httpx.ReadTimeout("hung"),
        ResponseError("model not found", 404),
    ],
)
def test_the_cloud_model_answers_when_the_local_one_fails(error):
    local = FakeModel("qwen3.5:9b", error=error)
    cloud = FakeModel("gpt-cloud", "cloud answer", attr="model_name")
    response = ModelFailover(local, cloud).invoke(QUESTION, ["tool"])

    assert response.content == "cloud answer"
    assert response.response_metadata[ANSWERED_BY] == {"location": "cloud", "model": "gpt-cloud", "reason": "fallback"}
    assert cloud.bound == [["tool"]]  # same tools, same rules


def test_other_errors_are_not_hidden_by_the_fallback():
    local = FakeModel("qwen3.5:9b", error=ValueError("bug in our code"))
    cloud = FakeModel("gpt-cloud", attr="model_name")
    with pytest.raises(ValueError):
        ModelFailover(local, cloud).invoke(QUESTION, [])
    assert cloud.calls == 0


def test_without_a_cloud_model_a_local_failure_is_raised():
    with pytest.raises(httpx.ConnectError):
        ModelFailover(FakeModel("qwen3.5:9b", error=DOWN), None).invoke(QUESTION, [])


def test_after_a_failure_the_local_model_is_skipped_for_the_cooldown():
    clock = Clock()
    local = FakeModel("qwen3.5:9b", error=DOWN)
    cloud = FakeModel("gpt-cloud", attr="model_name")
    failover = ModelFailover(local, cloud, clock=clock)

    failover.invoke(QUESTION, [])
    clock.now += COOLDOWN_SECONDS - 1
    failover.invoke(QUESTION, [])
    assert (local.calls, cloud.calls) == (1, 2)  # no second 30 s wait on a dead M5

    clock.now += 2
    local.error = None
    response = failover.invoke(QUESTION, [])
    assert local.calls == 2  # tried again after the cooldown, and it's back
    assert response.response_metadata[ANSWERED_BY]["location"] == "local"


def test_answered_by_reports_cloud_if_any_step_used_it():
    local = AIMessage("a", response_metadata={ANSWERED_BY: {"location": "local", "model": "qwen3.5:9b"}})
    cloud = AIMessage("b", response_metadata={ANSWERED_BY: {"location": "cloud", "model": "gpt-cloud"}})
    earlier_turn = AIMessage("from history")  # no tag: not part of this run

    assert answered_by([earlier_turn, local]) == {"location": "local", "model": "qwen3.5:9b"}
    assert answered_by([local, cloud, local]) == {"location": "cloud", "model": "gpt-cloud"}
    assert answered_by([earlier_turn, HumanMessage("hi")]) is None  # e.g. refused before any model ran


def test_through_the_real_graph_a_dead_m5_is_answered_by_the_cloud(monkeypatch):
    import agents.manager_graph as manager_graph
    from agents.api import build_response

    cloud = FakeModel("gpt-cloud", "Here's what I can tell you.", attr="model_name")
    monkeypatch.setattr(manager_graph, "get_chat_model", lambda: FakeModel("qwen3.5:9b", error=DOWN))
    monkeypatch.setattr(manager_graph, "get_fallback_chat_model", lambda: cloud)

    graph = manager_graph.build_manager_graph()
    messages = graph.invoke({"messages": [HumanMessage("What is our overtime policy?")]})["messages"]

    response = build_response(messages, "run-1")
    assert response.answer == "Here's what I can tell you."
    assert response.answered_by.model_dump() == {"location": "cloud", "model": "gpt-cloud", "reason": "fallback"}
    assert "search_restaurant_docs" in {tool.name for tool in cloud.bound[0]}  # same tools as local


def test_block_list_replies_become_plain_text():
    # OpenAI's Responses API returns the answer as content blocks, not a string.
    blocks = [
        {"type": "reasoning", "summary": []},
        {"type": "text", "text": "You have 10,100 grams", "annotations": []},
        {"type": "text", "text": " of basmati rice."},
        {"type": "function_call", "name": "x", "arguments": "{}"},
    ]
    cloud = FakeModel("gpt-cloud", attr="model_name")
    cloud.invoke = lambda messages: AIMessage(content=blocks)
    response = ModelFailover(FakeModel("qwen3.5:9b", error=DOWN), cloud).invoke(QUESTION, [])

    assert response.content == "You have 10,100 grams of basmati rice."


def test_a_tool_call_reply_with_only_call_blocks_has_empty_text():
    cloud = FakeModel("gpt-cloud", attr="model_name")
    cloud.invoke = lambda messages: AIMessage(
        content=[{"type": "function_call", "name": "get_stock_levels", "arguments": "{}"}],
        tool_calls=[{"name": "get_stock_levels", "args": {}, "id": "c1"}])
    response = ModelFailover(FakeModel("qwen3.5:9b"), cloud).invoke(QUESTION, [], prefer_cloud=True)

    assert response.content == ""
    assert response.tool_calls[0]["name"] == "get_stock_levels"


def test_a_cloud_skill_runs_locally_when_the_cloud_cannot_be_reached():
    import openai

    offline = openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
    local = FakeModel("qwen3.5:9b", "local draft")
    cloud = FakeModel("gpt-cloud", error=offline, attr="model_name")

    response = ModelFailover(local, cloud).invoke(QUESTION, ["get_reviews"], prefer_cloud=True)

    assert response.content == "local draft"
    assert response.response_metadata[ANSWERED_BY] == {"location": "local", "model": "qwen3.5:9b"}
    assert local.bound == [["get_reviews"]]


def test_other_cloud_errors_are_not_hidden_for_a_cloud_skill():
    local = FakeModel("qwen3.5:9b", "local draft")
    cloud = FakeModel("gpt-cloud", error=ValueError("bad schema"), attr="model_name")

    with pytest.raises(ValueError):
        ModelFailover(local, cloud).invoke(QUESTION, [], prefer_cloud=True)
    assert local.calls == 0
