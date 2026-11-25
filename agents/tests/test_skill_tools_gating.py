import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.manager_graph import BASE_TOOLS, TOOLS, active_tools
from agents.skills import SKILLS_DIR, load_skills, shipped_skills


def names(tools) -> set[str]:
    return {tool.name for tool in tools}


def loaded(skill: str, call_id: str = "s1") -> list:
    return [
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": skill}, "id": call_id}]),
        ToolMessage(content=json.dumps({"skill": skill, "instructions": "..."}), name="load_skill", tool_call_id=call_id),
    ]


def test_skill_tools_are_hidden_until_the_skill_is_loaded():
    assert "get_reviews" not in names(active_tools([HumanMessage("Any bad reviews?")]))
    assert "load_skill" in names(active_tools([HumanMessage("Any bad reviews?")]))


def test_loading_a_skill_unlocks_its_tools():
    history = [HumanMessage("Any bad reviews?"), *loaded("review-watch")]

    assert names(active_tools(history)) == names(BASE_TOOLS) | {"get_reviews"}


def test_a_failed_load_unlocks_nothing():
    history = [
        HumanMessage("Any bad reviews?"),
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": "x"}, "id": "s1"}]),
        ToolMessage(content=json.dumps({"error": "invalid_request", "detail": "Unknown skill."}),
                    name="load_skill", tool_call_id="s1"),
    ]

    assert names(active_tools(history)) == names(BASE_TOOLS)


def test_unlocks_last_only_for_the_current_question():
    history = [HumanMessage("Any bad reviews?"), *loaded("review-watch"), AIMessage("Done."), HumanMessage("Sales today?")]

    assert "get_reviews" not in names(active_tools(history))


def test_every_tool_a_skill_lists_exists_and_the_tool_node_can_run_it():
    every = names(TOOLS)
    for skill in shipped_skills().values():
        assert set(skill.tools) <= every, skill.name


def test_review_watch_unlocks_get_reviews():
    assert shipped_skills()["review-watch"].tools == ("get_reviews",)


def test_skill_tools_line_is_parsed(tmp_path):
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Demo.\ntools: get_reviews, fetch_page\n---\n1. Go.", encoding="utf-8"
    )

    assert load_skills(tmp_path)["demo"].tools == ("get_reviews", "fetch_page")


@pytest.mark.parametrize("line", ["tools:", ""])
def test_skill_without_tools_unlocks_nothing(tmp_path, line):
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "SKILL.md").write_text(f"---\nname: demo\ndescription: Demo.\n{line}\n---\n1. Go.", encoding="utf-8")

    assert load_skills(tmp_path)["demo"].tools == ()
