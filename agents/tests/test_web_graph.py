"""The web tools through the real compiled graph, with a scripted model (no Ollama, no Tavily)."""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import agents.manager_graph as manager_graph
from agents.tools.web_safety import normalize_url

SUPPLIER_URL = "https://www.restaurantdepot.com/rice"
SEARCH_RESULT = {
    "trust": "untrusted_web_content", "notice": "n", "query": "wholesale basmati rice",
    "results": [{"title": "Depot", "url": SUPPLIER_URL, "snippet": "Basmati 20 lb $31.99"}], "summary": "s",
}


class ScriptedModel:
    """Returns the given replies in order, whatever tools are bound."""

    def __init__(self, replies: list[AIMessage]):
        self.replies = iter(replies)
        self.bound: list[set[str]] = []

    def bind_tools(self, tools):
        self.bound.append({tool.name for tool in tools})
        return self

    def invoke(self, messages):
        return next(self.replies)


def call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@pytest.fixture
def web_calls(monkeypatch):
    seen = {"search": [], "page": []}

    def fake_search(query, question):
        seen["search"].append((query, question))
        return SEARCH_RESULT, []

    def fake_page(url, allowed):
        seen["page"].append((url, allowed))
        return {"trust": "untrusted_web_content", "notice": "n", "url": SUPPLIER_URL, "text": "$31.99", "truncated": False}, []

    monkeypatch.setattr("agents.tools.web_tools.search_web_with_images", fake_search)
    monkeypatch.setattr("agents.tools.web_tools.read_page_with_images", fake_page)
    return seen


def run(monkeypatch, replies: list[AIMessage], question: str) -> tuple[list, ScriptedModel]:
    model = ScriptedModel(replies)
    monkeypatch.setattr(manager_graph, "get_chat_model", lambda: model)
    graph = manager_graph.build_manager_graph()
    return graph.invoke({"messages": [HumanMessage(question)]}, config={"recursion_limit": 12})["messages"], model


def test_web_search_without_the_skill_is_refused_and_never_runs(monkeypatch, web_calls):
    messages, _ = run(monkeypatch, [call("web_search", {"query": "rice"}, "w1"), AIMessage("Sorry.")], "Find rice")

    refusal = next(m for m in messages if isinstance(m, ToolMessage))
    assert refusal.name == "web_search" and json.loads(refusal.content)["error"] == "invalid_request"
    assert web_calls["search"] == []


def test_supplier_skill_runs_search_then_page_with_this_questions_links(monkeypatch, web_calls):
    replies = [
        call("load_skill", {"name": "supplier-check"}, "s1"),
        call("web_search", {"query": "wholesale basmati rice"}, "w1"),
        call("fetch_page", {"url": SUPPLIER_URL}, "f1"),
        AIMessage(f"Restaurant Depot: {SUPPLIER_URL}, $31.99 for 20 lb."),
    ]

    messages, model = run(monkeypatch, replies, "Find a basmati rice supplier")

    assert "web_search" not in model.bound[0] and "web_search" in model.bound[1]
    assert web_calls["search"] == [("wholesale basmati rice", "Find a basmati rice supplier")]
    assert web_calls["page"] == [(SUPPLIER_URL, {normalize_url(SUPPLIER_URL): SUPPLIER_URL})]
    assert messages[-1].content.endswith(f"Web sources (public pages, not verified): {SUPPLIER_URL}")


def test_a_blank_reply_after_tool_results_is_retried_once_without_tools(monkeypatch, web_calls):
    replies = [
        call("load_skill", {"name": "supplier-check"}, "s1"),
        call("web_search", {"query": "wholesale basmati rice"}, "w1"),
        call("fetch_page", {"url": SUPPLIER_URL}, "f1"),
        AIMessage(""),  # Ollama dropped a malformed tool call: no text, no calls
        AIMessage(f"Restaurant Depot: {SUPPLIER_URL}, $31.99 for 20 lb."),
    ]

    messages, model = run(monkeypatch, replies, "Find a basmati rice supplier")

    assert "$31.99" in messages[-1].content
    assert model.bound[-1] == set()  # the retry could only write text
    assert manager_graph.EMPTY_RESPONSE_FALLBACK not in messages[-1].content


def test_a_blank_reply_without_tool_results_is_not_retried(monkeypatch, web_calls):
    messages, model = run(monkeypatch, [AIMessage("")], "Hello?")

    assert messages[-1].content == manager_graph.EMPTY_RESPONSE_FALLBACK
    assert len(model.bound) == 1


def test_a_price_no_page_showed_is_replaced_in_the_answer(monkeypatch, web_calls):
    replies = [
        call("load_skill", {"name": "supplier-check"}, "s1"),
        call("web_search", {"query": "wholesale basmati rice"}, "w1"),
        call("fetch_page", {"url": SUPPLIER_URL}, "f1"),
        AIMessage(f"1. Restaurant Depot ({SUPPLIER_URL}): $31.99 for 20 lb\n2. TradeWheel: $1.85/kg, MOQ 30 kg\n"
                  "3. Range: $1–3/kg"),
    ]

    messages, _ = run(monkeypatch, replies, "Find a basmati rice supplier")

    answer = messages[-1].content
    assert "$31.99" in answer
    assert "$1.85" not in answer and "$1–3" not in answer
    assert answer.count(manager_graph.UNVERIFIED_PRICE) == 2


def test_prices_are_not_checked_when_no_web_tool_ran():
    from langchain_core.messages import AIMessage as AI

    sales = ToolMessage(content=json.dumps({"sales_revenue": "4593.15"}), name="get_sales_for_period",
                        tool_call_id="t1")

    assert manager_graph.remove_unverified_prices(AI("Revenue was $4,593.15."), [HumanMessage("q"), sales]) is None


def test_after_the_per_tool_cap_refuses_a_call_the_model_must_answer_without_tools(monkeypatch, web_calls):
    # Live QA 2026-12-03: "How much did we waste this month?" kept calling the waste
    # tool step after step (134-200 s). After a cap refusal, the next pass writes text only.
    many = AIMessage(content="", tool_calls=[
        {"name": "load_skill", "args": {"name": "supplier-check"}, "id": f"s{i}"}
        for i in range(manager_graph.MAX_CALLS_PER_TOOL + 1)
    ])
    replies = [many, AIMessage("Here is what I found so far; which items do you want?")]

    messages, model = run(monkeypatch, replies, "Check everything")

    assert model.bound[-1] == set()
    assert messages[-1].content.startswith("Here is what I found")
