"""The fixed answer to "which AI are you / is my data sent to the cloud?" (agents/about.py).

Live QA 2026-12-03: qwen3.5:9b answered "I don't have access to information about
my underlying model" (2/2), and the cloud model "I can't confirm whether your data
is sent to the cloud". Expo visitors ask exactly this, so code answers it from the
real configuration.
"""

import pytest

from agents.about import about_reply, is_about_question
from agents.evals.routing_eval import CASES


@pytest.mark.parametrize(
    "question",
    [
        "Which AI model are you, and is my data sent to the cloud?",
        "What model do you use?",
        "Which LLM is this?",
        "Is my data sent to the cloud?",
        "Does our data leave this computer?",
        "Are you ChatGPT?",
        "Is this private?",
        "Where is my data stored?",
    ],
)
def test_questions_about_the_ai_or_data_privacy_are_recognised(question):
    assert is_about_question(question)


@pytest.mark.parametrize(
    "question",
    [
        "What were our best sellers last week?",
        "What can you do?",
        "Which dish should I take off the menu?",
        "What is our privacy policy for guest allergies?",
        "Compare this week with last week. What changed?",
        "What's our average order value this week?",
    ],
)
def test_restaurant_questions_are_not_mistaken_for_it(question):
    assert not is_about_question(question)


def test_no_routing_eval_question_is_intercepted():
    assert [case.question for case in CASES if is_about_question(case.question)] == []


def test_reply_names_the_local_model_and_the_labelled_cloud_cases(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3.5:9b")
    monkeypatch.setenv("CLOUD_FALLBACK", "on")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-terra")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    reply = about_reply()
    assert "qwen3.5:9b" in reply and "locally" in reply
    assert "gpt-6.1-terra" in reply and "review" in reply and "backup" in reply
    assert "Tavily" in reply
    assert "shows which model" in reply


def test_reply_without_a_cloud_model_says_nothing_goes_to_a_cloud_ai(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3.5:9b")
    monkeypatch.setenv("CLOUD_FALLBACK", "off")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    reply = about_reply()
    assert "No cloud AI model is set up" in reply
    assert "gpt" not in reply and "Tavily" not in reply
