import json
from pathlib import Path

import pytest
from langchain_core.utils.function_calling import convert_to_openai_tool

from agents.skills import SKILLS_DIR, Skill, load_skills, skill_index
from agents.tools.skill_tools import get_skill_instructions, load_skill


def write_skill(root: Path, folder: str, text: str) -> None:
    (root / folder).mkdir(parents=True)
    (root / folder / "SKILL.md").write_text(text, encoding="utf-8")


VALID = "---\nname: demo-skill\ndescription: Does a demo thing.\n---\n1. Call a tool.\n2. Answer.\n"


def test_loads_name_description_and_steps(tmp_path):
    write_skill(tmp_path, "demo-skill", VALID)

    skills = load_skills(tmp_path)

    assert skills == {
        "demo-skill": Skill(name="demo-skill", description="Does a demo thing.", instructions="1. Call a tool.\n2. Answer.")
    }


@pytest.mark.parametrize(
    "text",
    [
        "no front matter at all",
        "---\nname: demo-skill\n---\nsteps",  # no description
        "---\ndescription: x\n---\nsteps",  # no name
        "---\nname: other-name\ndescription: x\n---\nsteps",  # name must match folder
        "---\nname: demo-skill\ndescription: x\n---\n   ",  # no steps
        "---\nname: demo-skill\ndescription: " + "x" * 300 + "\n---\nsteps",  # description too long for the index
    ],
)
def test_malformed_skill_files_fail_loudly(tmp_path, text):
    write_skill(tmp_path, "demo-skill", text)

    with pytest.raises(ValueError):
        load_skills(tmp_path)


def test_folders_without_a_skill_file_are_ignored(tmp_path):
    (tmp_path / "__pycache__").mkdir()
    write_skill(tmp_path, "demo-skill", VALID)

    assert list(load_skills(tmp_path)) == ["demo-skill"]


def test_index_lists_one_line_per_skill_sorted(tmp_path):
    write_skill(tmp_path, "b-skill", "---\nname: b-skill\ndescription: Second.\n---\nsteps")
    write_skill(tmp_path, "a-skill", "---\nname: a-skill\ndescription: First.\n---\nsteps")

    assert skill_index(load_skills(tmp_path)) == "- a-skill: First.\n- b-skill: Second."


def test_shipped_skills_load():
    skills = load_skills(SKILLS_DIR)

    assert "review-watch" in skills
    assert "get_reviews" in skills["review-watch"].instructions


def test_load_skill_returns_the_steps():
    result = get_skill_instructions("review-watch")

    assert result["skill"] == "review-watch"
    assert "get_reviews" in result["instructions"]


def test_load_skill_accepts_loose_spelling():
    assert get_skill_instructions("  Review Watch ")["skill"] == "review-watch"


def test_unknown_skill_is_an_invalid_request_that_lists_real_skills():
    result = get_skill_instructions("order-food")

    assert result["error"] == "invalid_request"
    assert "review-watch" in result["detail"]


def test_load_skill_tool_takes_only_a_name():
    schema = load_skill.tool_call_schema.model_json_schema()

    assert list(schema["properties"]) == ["name"]
    json.dumps(load_skill.invoke({"name": "review-watch"}))  # JSON-safe for the ToolMessage


def test_load_skill_schema_only_allows_real_skill_names():
    # A small model asked for load_skill("overtime") on a policy question; the
    # schema now lists the only valid names, so the model sees there is no such skill.
    schema = convert_to_openai_tool(load_skill)["function"]["parameters"]  # what the model is sent

    assert schema["properties"]["name"]["enum"] == sorted(load_skills(SKILLS_DIR))


def test_daily_briefing_ships_and_unlocks_reviews():
    skill = load_skills(SKILLS_DIR)["daily-briefing"]

    assert skill.tools == ("get_reviews",)
    assert "compare_sales" in skill.instructions
