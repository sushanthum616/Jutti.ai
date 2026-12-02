"""AGENT_SKILLS=off removes the skill index from the prompt for models that cannot use it.

On qwen2.5:3b the index ("call load_skill when a request matches") pulled policy
questions to load_skill (2/15 reached search_restaurant_docs). Removing only the index
fixed that (15/15). Removing the load_skill tool as well made the 3B return empty
replies for some tool calls (chickpea waste 0/10), so the tool list stays the same.
"""

import pytest

from agents.manager_graph import active_tools, build_system_prompt
from agents.skills import skills_enabled
from agents.tools.skill_tools import get_skill_instructions


def names(tools) -> set[str]:
    return {tool.name for tool in tools}


@pytest.mark.parametrize("value", ["on", "ON", "true", "1", " on "])
def test_skills_are_enabled_by_these_values(monkeypatch, value):
    monkeypatch.setenv("AGENT_SKILLS", value)

    assert skills_enabled() is True


@pytest.mark.parametrize("value", ["off", "Off", "false", "0"])
def test_skills_are_disabled_by_these_values(monkeypatch, value):
    monkeypatch.setenv("AGENT_SKILLS", value)

    assert skills_enabled() is False


def test_skills_are_enabled_by_default(monkeypatch):
    monkeypatch.delenv("AGENT_SKILLS", raising=False)

    assert skills_enabled() is True


def test_an_unclear_value_fails_loudly(monkeypatch):
    monkeypatch.setenv("AGENT_SKILLS", "maybe")

    with pytest.raises(ValueError, match="AGENT_SKILLS"):
        skills_enabled()


def test_skills_off_keeps_the_same_tool_list(monkeypatch):
    # Changing the tool list destabilized the 3B's tool calls; only the prompt changes.
    monkeypatch.setenv("AGENT_SKILLS", "on")
    with_skills = names(active_tools([]))
    monkeypatch.setenv("AGENT_SKILLS", "off")

    assert names(active_tools([])) == with_skills


def test_skills_off_removes_the_skill_section_from_the_prompt(monkeypatch):
    monkeypatch.setenv("AGENT_SKILLS", "off")
    prompt = build_system_prompt()

    assert "load_skill" not in prompt
    assert "review-watch" not in prompt


def test_skills_on_keeps_the_skill_section(monkeypatch):
    monkeypatch.setenv("AGENT_SKILLS", "on")

    assert "load_skill" in build_system_prompt()


def test_unknown_skill_points_policy_questions_to_the_document_search():
    result = get_skill_instructions("overtime-policy")

    assert result["error"] == "invalid_request"
    assert "search_restaurant_docs" in result["detail"]


def test_prompt_asks_for_replies_in_the_managers_language():
    prompt = build_system_prompt()
    assert "same language as the manager's question" in prompt
    assert "tool arguments in English" in prompt  # ingredient names must still match the backend
    # English by default, no example languages: naming Hindi/Nepali made the 9B
    # answer an English question in Nepali (2/10 on Indian dish names, Dec 2).
    assert "Reply in English unless" in prompt
    assert "Hindi" not in prompt and "Nepali" not in prompt
