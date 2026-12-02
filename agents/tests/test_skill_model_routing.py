"""Skills marked `model: cloud` run on the cloud model; everything else stays local."""

import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import agents.manager_graph as manager_graph
from agents.llm.failover import ANSWERED_BY, ModelFailover
from agents.manager_graph import wants_cloud
from dataclasses import replace

from agents.skills import Skill, load_skills, shipped_skills
from agents.tests.test_failover import QUESTION, FakeModel


def write_skill(root, folder, model_line=""):
    (root / folder).mkdir()
    (root / folder / "SKILL.md").write_text(
        f"---\nname: {folder}\ndescription: Demo.\n{model_line}---\n1. Do it.\n", encoding="utf-8"
    )


def test_skills_run_locally_unless_they_say_cloud(tmp_path):
    write_skill(tmp_path, "plain")
    write_skill(tmp_path, "heavy", "model: cloud\n")
    skills = load_skills(tmp_path)
    assert (skills["plain"].model, skills["heavy"].model) == ("local", "cloud")


def test_an_unknown_model_line_fails_loudly(tmp_path):
    write_skill(tmp_path, "odd", "model: gpt-anything\n")
    with pytest.raises(ValueError, match="model"):
        load_skills(tmp_path)


def loaded(skill: str) -> list:
    return [
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": skill}, "id": "s1"}]),
        ToolMessage(content=json.dumps({"skill": skill, "instructions": "..."}), name="load_skill", tool_call_id="s1"),
    ]


@pytest.fixture
def skills(monkeypatch):
    fake = {
        "heavy": Skill(name="heavy", description="d", instructions="i", model="cloud"),
        "plain": Skill(name="plain", description="d", instructions="i"),
    }
    monkeypatch.setattr(manager_graph, "shipped_skills", lambda: fake)
    return fake


def test_wants_cloud_only_after_a_cloud_skill_is_loaded_for_this_question(skills):
    assert not wants_cloud([HumanMessage("Compare prices nearby")])
    assert wants_cloud([HumanMessage("Compare prices nearby"), *loaded("heavy")])
    assert not wants_cloud([HumanMessage("Catch me up"), *loaded("plain")])
    # A cloud skill from an earlier question doesn't carry over.
    assert not wants_cloud([HumanMessage("q1"), *loaded("heavy"), AIMessage("done"), HumanMessage("Sales?")])


def test_prefer_cloud_uses_the_cloud_model_and_says_why():
    local, cloud = FakeModel("qwen3.5:9b"), FakeModel("gpt-cloud", "cloud answer", attr="model_name")
    response = ModelFailover(local, cloud).invoke(QUESTION, [], prefer_cloud=True)

    assert (local.calls, cloud.calls) == (0, 1)
    assert response.response_metadata[ANSWERED_BY] == {"location": "cloud", "model": "gpt-cloud", "reason": "skill"}


def test_prefer_cloud_without_a_cloud_model_stays_local():
    local = FakeModel("qwen3.5:9b", "local answer")
    response = ModelFailover(local, None).invoke(QUESTION, [], prefer_cloud=True)
    assert response.response_metadata[ANSWERED_BY]["location"] == "local"


def test_a_fallback_says_it_was_a_fallback():
    local = FakeModel("qwen3.5:9b", error=httpx.ConnectError("refused"))
    cloud = FakeModel("gpt-cloud", attr="model_name")
    response = ModelFailover(local, cloud).invoke(QUESTION, [])
    assert response.response_metadata[ANSWERED_BY]["reason"] == "fallback"


def test_through_the_graph_the_9b_picks_the_skill_and_the_cloud_runs_it(monkeypatch):
    real = shipped_skills()
    as_cloud = {**real, "supplier-check": replace(real["supplier-check"], model="cloud")}
    monkeypatch.setattr(manager_graph, "shipped_skills", lambda: as_cloud)
    local = FakeModel("qwen3.5:9b")
    local.invoke = lambda messages: AIMessage(
        content="", tool_calls=[{"name": "load_skill", "args": {"name": "supplier-check"}, "id": "s1"}])
    cloud = FakeModel("gpt-cloud", "Suppliers nearby: …", attr="model_name")
    monkeypatch.setattr(manager_graph, "get_chat_model", lambda: local)
    monkeypatch.setattr(manager_graph, "get_fallback_chat_model", lambda: cloud)

    graph = manager_graph.build_manager_graph()
    messages = graph.invoke({"messages": [HumanMessage("Find rice suppliers nearby")]},
                            config={"recursion_limit": 8})["messages"]

    assert messages[-1].content == "Suppliers nearby: …"
    assert messages[-1].response_metadata[ANSWERED_BY]["reason"] == "skill"
    assert cloud.calls == 1
    assert "web_search" in {tool.name for tool in cloud.bound[0]}  # the skill's tools, on the cloud model


def test_shipped_skills_use_the_cloud_only_where_the_eval_showed_it_helps():
    # 2026-12-02 skill eval: review replies 3/6 on the 9B vs 6/6 on gpt-6.1-terra;
    # briefing and supplier search already pass on the 9B.
    models = {name: skill.model for name, skill in shipped_skills().items()}
    assert models == {"review-watch": "cloud", "daily-briefing": "local", "supplier-check": "local"}
