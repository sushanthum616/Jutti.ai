import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.manager_graph import EMPTY_RESPONSE_FALLBACK, cite_policy_sources
from agents.rag.index import Hit
from agents.rag.loader import Section
from agents.tools.docs_tools import MIN_SCORE, TOP_K, search_restaurant_docs, search_docs_for

OVERTIME = Section("staff-handbook.md", "Staff Handbook", "Overtime", "Overtime is paid at 1.5 times the rate.")
BREAKS = Section("staff-handbook.md", "Staff Handbook", "Breaks and meals", "One 30-minute meal break.")
CLOSING = Section("opening-and-closing.md", "Opening and Closing Procedures", "Closing checklist", "Clean.")


class FakeIndex:
    def __init__(self, hits=(), error: Exception | None = None):
        self.hits = list(hits)
        self.error = error
        self.calls = []

    def search(self, query: str, k: int) -> list[Hit]:
        self.calls.append((query, k))
        if self.error:
            raise self.error
        return self.hits[:k]


def search(query="overtime policy", hits=(), **kwargs) -> dict:
    return search_docs_for(query, index=FakeIndex(hits, **kwargs))


def test_relevant_passages_come_back_with_their_citations():
    result = search(hits=[Hit(OVERTIME, 0.82), Hit(BREAKS, MIN_SCORE)])

    assert result["found"] is True
    assert [(p["citation"], p["text"]) for p in result["passages"]] == [
        ("Staff Handbook › Overtime", "Overtime is paid at 1.5 times the rate."),
        ("Staff Handbook › Breaks and meals", "One 30-minute meal break."),
    ]
    assert result["summary"] == (
        "Answer only from these restaurant policy passages.\n"
        "[Staff Handbook › Overtime] Overtime is paid at 1.5 times the rate.\n"
        "[Staff Handbook › Breaks and meals] One 30-minute meal break."
    )


def test_asks_the_index_for_the_top_k_sections():
    index = FakeIndex([Hit(OVERTIME, 0.9)])

    search_docs_for("  overtime policy  ", index=index)

    assert index.calls == [("overtime policy", TOP_K)]


def test_weak_matches_are_dropped_and_nothing_relevant_is_said_plainly():
    result = search("what's the weather?", hits=[Hit(OVERTIME, MIN_SCORE - 0.01)])

    assert result == {
        "found": False,
        "passages": [],
        "summary": "No restaurant policy document covers this question, so there is no policy to quote.",
    }


@pytest.mark.parametrize("query", ["", "  ", "ab", "x" * 301])
def test_query_length_is_checked(query):
    assert search(query)["error"] == "invalid_request"


def test_search_failures_are_unavailable_never_an_invented_policy():
    result = search(error=ConnectionError("embedding service down"))

    assert result == {
        "error": "data_unavailable",
        "detail": "Policy data is unavailable: the policy search could not be completed.",
    }


def test_tool_takes_one_query_argument():
    assert set(search_restaurant_docs.args) == {"query"}


# --- citations appended in code --------------------------------------------


def docs_result(found_hits) -> ToolMessage:
    import json

    return ToolMessage(content=json.dumps(search(hits=found_hits)), name="search_restaurant_docs", tool_call_id="d1")


def test_sources_are_appended_to_an_answer_that_used_policy_passages():
    history = [HumanMessage("Overtime?"), docs_result([Hit(OVERTIME, 0.9), Hit(BREAKS, 0.7)])]

    cited = cite_policy_sources(AIMessage("Overtime is paid at 1.5x."), history)

    assert cited == (
        "Overtime is paid at 1.5x.\n\nSources: Staff Handbook › Overtime; Staff Handbook › Breaks and meals"
    )


def test_no_sources_without_policy_passages_in_this_turn():
    earlier_turn = [HumanMessage("Overtime?"), docs_result([Hit(OVERTIME, 0.9)]), AIMessage("1.5x.")]
    history = [*earlier_turn, HumanMessage("Thanks!")]

    assert cite_policy_sources(AIMessage("You're welcome."), history) is None
    assert cite_policy_sources(AIMessage("Nothing."), [HumanMessage("Weather?"), docs_result([])]) is None


def test_no_sources_on_a_tool_call_turn():
    history = [HumanMessage("Overtime?"), docs_result([Hit(OVERTIME, 0.9)])]
    calling = AIMessage("", tool_calls=[{"name": "search_restaurant_docs", "args": {"query": "x"}, "id": "2"}])

    assert cite_policy_sources(calling, history) is None


def test_a_section_cited_twice_is_listed_once():
    history = [HumanMessage("Closing?"), docs_result([Hit(CLOSING, 0.9)]), docs_result([Hit(CLOSING, 0.8)])]

    assert cite_policy_sources(AIMessage("Clean."), history).endswith(
        "Sources: Opening and Closing Procedures › Closing checklist"
    )


def test_no_sources_on_the_fallback_message():
    # The fallback says no answer was produced; sources under it would claim otherwise.
    history = [HumanMessage("Overtime?"), docs_result([Hit(OVERTIME, 0.9)])]

    assert cite_policy_sources(AIMessage(EMPTY_RESPONSE_FALLBACK), history) is None
