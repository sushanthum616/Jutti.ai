"""The web tools inside the agent: skill gating, the code-appended source line, step labels."""

import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.manager_graph import (
    BASE_TOOLS,
    MAX_WEB_SOURCES,
    TOOLS,
    active_tools,
    cite_web_sources,
    split_tool_calls,
)
from agents.skills import shipped_skills
from agents.streaming import step_label


def names(tools) -> set[str]:
    return {tool.name for tool in tools}


def tool_message(name: str, content: dict, call_id: str) -> ToolMessage:
    return ToolMessage(content=json.dumps(content), name=name, tool_call_id=call_id)


def search(urls: list[str], call_id: str = "w1") -> ToolMessage:
    results = [{"title": f"t{i}", "url": url, "snippet": "s"} for i, url in enumerate(urls)]
    return tool_message("web_search", {"trust": "untrusted_web_content", "notice": "n", "query": "q",
                                       "results": results, "summary": "s"}, call_id)


def page(url: str, call_id: str = "f1") -> ToolMessage:
    return tool_message("fetch_page", {"trust": "untrusted_web_content", "notice": "n", "url": url,
                                       "text": "t", "truncated": False}, call_id)


def test_web_tools_are_skill_only_and_runnable():
    assert {"web_search", "fetch_page"}.isdisjoint(names(BASE_TOOLS))
    assert {"web_search", "fetch_page"} <= names(TOOLS)


def test_supplier_check_unlocks_exactly_the_web_tools():
    assert set(shipped_skills()["supplier-check"].tools) == {"web_search", "fetch_page"}
    history = [
        HumanMessage("Find a basmati rice supplier"),
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": "supplier-check"}, "id": "s1"}]),
        tool_message("load_skill", {"skill": "supplier-check", "instructions": "..."}, "s1"),
    ]

    assert names(active_tools(history)) == names(BASE_TOOLS) | {"web_search", "fetch_page"}


def test_web_tools_stay_hidden_without_the_skill():
    assert "web_search" not in names(active_tools([HumanMessage("Search the web for rice")]))


def test_sources_are_the_pages_read_and_links_the_answer_used():
    history = [HumanMessage("Find rice"), search(["https://a.com/rice", "https://b.com/rice", "https://c.com/rice"]),
               page("https://b.com/rice")]

    cited = cite_web_sources(AIMessage("Try B, or A at https://a.com/rice/."), history)

    assert cited == ("Try B, or A at https://a.com/rice/.\n\n"
                     "Web sources (public pages, not verified): https://b.com/rice; https://a.com/rice")


def test_links_the_web_tools_did_not_return_are_not_cited():
    history = [HumanMessage("Find rice"), search(["https://a.com/rice"]), page("https://a.com/rice")]

    cited = cite_web_sources(AIMessage("Also try https://made-up.com."), history)

    assert "made-up.com" not in cited.split("\n\n")[-1]


def test_search_results_are_listed_only_when_the_answer_used_no_page_or_link():
    urls = [f"https://s{i}.com/" for i in range(10)]

    cited = cite_web_sources(AIMessage("Several wholesalers sell rice."), [HumanMessage("Find rice"), search(urls)])

    assert cited.count("https://") == MAX_WEB_SOURCES


def test_no_web_sources_line_without_web_results():
    error = tool_message("web_search", {"error": "data_unavailable", "detail": "x"}, "w1")

    assert cite_web_sources(AIMessage("Search is down."), [HumanMessage("Find rice"), error]) is None
    assert cite_web_sources(AIMessage("Hi."), [HumanMessage("Hi")]) is None


def test_web_sources_come_only_from_this_question():
    history = [HumanMessage("Find rice"), search(["https://old.com/"]), AIMessage("Old."), HumanMessage("Thanks")]

    assert cite_web_sources(AIMessage("You're welcome."), history) is None


def test_no_web_sources_on_a_tool_call():
    call = AIMessage(content="", tool_calls=[{"name": "fetch_page", "args": {"url": "https://a.com"}, "id": "f2"}])

    assert cite_web_sources(call, [HumanMessage("Find rice"), search(["https://a.com"])]) is None


def test_step_labels_for_web_tools():
    assert step_label("web_search", {"query": "wholesale basmati rice"}) == 'Searching the web for "wholesale basmati rice"'
    assert step_label("fetch_page", {"url": "https://www.restaurantdepot.com/rice?x=1"}) == "Reading www.restaurantdepot.com"
    assert step_label("fetch_page", {"url": "not a url"}) == "Reading a web page"


def calls(*names_: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": n, "args": {}, "id": f"c{i}"} for i, n in enumerate(names_)])


def test_a_skill_only_tool_called_without_its_skill_is_refused_not_run():
    history = [HumanMessage("Find rice")]

    permitted, refused = split_tool_calls(calls("web_search", "get_stock_levels"), history)

    assert [c["name"] for c in permitted] == ["get_stock_levels"]
    assert len(refused) == 1 and refused[0].name == "web_search" and refused[0].tool_call_id == "c0"
    assert json.loads(refused[0].content)["error"] == "invalid_request"
    assert "load_skill" in json.loads(refused[0].content)["detail"]


def test_skill_only_tools_run_once_their_skill_is_loaded():
    history = [
        HumanMessage("Find a basmati rice supplier"),
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": "supplier-check"}, "id": "s1"}]),
        tool_message("load_skill", {"skill": "supplier-check", "instructions": "..."}, "s1"),
    ]

    permitted, refused = split_tool_calls(calls("web_search", "fetch_page"), history)

    assert [c["name"] for c in permitted] == ["web_search", "fetch_page"] and refused == []


def test_a_review_skill_does_not_unlock_the_web():
    history = [
        HumanMessage("Reviews?"),
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": "review-watch"}, "id": "s1"}]),
        tool_message("load_skill", {"skill": "review-watch", "instructions": "..."}, "s1"),
    ]

    permitted, refused = split_tool_calls(calls("get_reviews", "web_search"), history)

    assert [c["name"] for c in permitted] == ["get_reviews"]
    assert [m.name for m in refused] == ["web_search"]


def test_unknown_tools_are_refused():
    permitted, refused = split_tool_calls(calls("send_email"), [HumanMessage("Email the supplier")])

    assert permitted == [] and json.loads(refused[0].content)["error"] == "invalid_request"


def test_a_third_page_in_one_question_is_refused_not_run():
    history = [
        HumanMessage("Find a basmati rice supplier"),
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": "supplier-check"}, "id": "s1"}]),
        tool_message("load_skill", {"skill": "supplier-check", "instructions": "..."}, "s1"),
    ]
    three = AIMessage(content="", tool_calls=[{"name": "fetch_page", "args": {"url": f"https://s{i}.com"}, "id": f"f{i}"}
                                              for i in range(3)])

    permitted, refused = split_tool_calls(three, [*history, three])

    assert [c["id"] for c in permitted] == ["f0", "f1"]
    assert [m.tool_call_id for m in refused] == ["f2"]
    assert "answer" in json.loads(refused[0].content)["detail"]


# Live QA 2026-12-03: "How much did we waste this month?" made the 9B call the waste
# tool 28 times in one step (93.5 s, past the page's 90 s limit).
def test_one_tool_called_too_many_times_at_once_is_capped():
    from agents.manager_graph import MAX_CALLS_PER_TOOL

    history = [HumanMessage("How much did we waste this month?")]
    permitted, refused = split_tool_calls(calls(*["get_ingredient_waste"] * 28), history)

    assert len(permitted) == MAX_CALLS_PER_TOOL
    assert len(refused) == 28 - MAX_CALLS_PER_TOOL
    detail = json.loads(refused[0].content)["detail"]
    assert "at most 8" in detail and "ask which" in detail


def test_a_week_of_daily_sales_still_fits_under_the_cap():
    # "Which day last week had the highest sales?" needs 7 calls.
    permitted, refused = split_tool_calls(calls(*["get_sales_for_dates"] * 7), [HumanMessage("Best day last week?")])
    assert len(permitted) == 7 and refused == []


def test_the_cap_counts_calls_already_made_for_this_question():
    # The 9B also asked ingredient by ingredient over many steps, until the step limit.
    earlier = [tool_message("get_ingredient_waste", {"ingredient": f"item {i}"}, f"w{i}") for i in range(7)]
    history = [HumanMessage("How much did we waste this month?"), *earlier]

    permitted, refused = split_tool_calls(calls("get_ingredient_waste", "get_ingredient_waste"), history)

    assert len(permitted) == 1 and len(refused) == 1


def test_a_new_question_starts_the_count_again():
    earlier = [tool_message("get_ingredient_waste", {}, f"w{i}") for i in range(8)]
    history = [HumanMessage("Waste this month?"), *earlier, AIMessage("..."), HumanMessage("And rice?")]

    permitted, refused = split_tool_calls(calls("get_ingredient_waste"), history)

    assert len(permitted) == 1 and refused == []
