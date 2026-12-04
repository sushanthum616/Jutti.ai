"""One-restaurant rule in the system prompt and the name lookup behind it.

M5 QA 2026-12-03: "What were sales at Takeaway R1 last week?" was answered with
Takeaway R2's numbers under R1's name. The till-shortage question missed the
cash-handling policy because the doc never said "till" or "short".
"""

import httpx
import pytest

from agents import restaurant_profile
from agents.manager_graph import build_system_prompt
from agents.rag.index import get_index
from agents.restaurant_profile import configured_restaurant_name


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch):
    monkeypatch.setattr(restaurant_profile, "_cache", {})
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "2")


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_prompt_names_the_only_restaurant_with_data():
    prompt = build_system_prompt(restaurant_name="Takeaway R2")
    assert "All your data is for Takeaway R2 only" in prompt
    assert "different restaurant or location" in prompt


def test_prompt_keeps_the_rule_when_the_name_is_unknown():
    assert "All your data is for this one restaurant only" in build_system_prompt()


def test_name_is_read_from_the_backend_and_cached():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={"id": 2, "name": " Takeaway R2 ", "currency": "USD"})

    client = _client(handler)
    assert configured_restaurant_name(client) == "Takeaway R2"
    assert configured_restaurant_name(client) == "Takeaway R2"
    assert calls == ["/api/v1/restaurants/2"]


@pytest.mark.parametrize(
    "response",
    [httpx.Response(404, json={"detail": "Restaurant not found"}), httpx.Response(200, json={"id": 2})],
)
def test_unusable_backend_answers_give_no_name_and_are_not_cached(response):
    calls = []

    def handler(request):
        calls.append(1)
        return response

    client = _client(handler)
    assert configured_restaurant_name(client) is None
    assert configured_restaurant_name(client) is None
    assert len(calls) == 2


def test_unreachable_backend_gives_no_name():
    def handler(request):
        raise httpx.ConnectError("down", request=request)

    assert configured_restaurant_name(_client(handler)) is None


def test_till_shortage_question_finds_the_cash_discrepancy_policy():
    hits = get_index().search("The till is $20 short at closing. What's the process?", 3)
    assert hits[0].section.citation == "Cash Handling › Cash discrepancies"
