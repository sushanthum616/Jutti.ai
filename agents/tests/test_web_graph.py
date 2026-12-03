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
