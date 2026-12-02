"""Cloud fallback configuration (agents/llm/provider.py, openai_provider.py). No network."""

import pytest

from agents.llm.openai_provider import CLOUD_TIMEOUT_SECONDS
from agents.llm.provider import get_fallback_chat_model


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("CLOUD_FALLBACK", "OPENAI_API_KEY", "OPENAI_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_the_fallback_is_off_by_default():
    assert get_fallback_chat_model() is None


def test_off_means_off_even_with_a_key(monkeypatch):
    monkeypatch.setenv("CLOUD_FALLBACK", "off")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "some-model")
    assert get_fallback_chat_model() is None


def test_on_builds_the_openai_model(monkeypatch):
    monkeypatch.setenv("CLOUD_FALLBACK", "on")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "some-model")

    model = get_fallback_chat_model()

    assert model.model_name == "some-model"
    assert model.request_timeout == CLOUD_TIMEOUT_SECONDS
    assert model.max_retries == 1


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"OPENAI_MODEL": "some-model"}, "OPENAI_API_KEY"),
        ({"OPENAI_API_KEY": "sk-test"}, "OPENAI_MODEL"),
        ({"OPENAI_API_KEY": "  ", "OPENAI_MODEL": "some-model"}, "OPENAI_API_KEY"),
    ],
)
def test_on_without_key_or_model_fails_at_startup(monkeypatch, env, message):
    monkeypatch.setenv("CLOUD_FALLBACK", "on")
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=message):
        get_fallback_chat_model()


def test_an_unknown_setting_is_an_error_not_a_silent_off(monkeypatch):
    monkeypatch.setenv("CLOUD_FALLBACK", "yes please")
    with pytest.raises(ValueError, match="CLOUD_FALLBACK"):
        get_fallback_chat_model()


def test_the_key_never_appears_in_the_error(monkeypatch):
    monkeypatch.setenv("CLOUD_FALLBACK", "on")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    with pytest.raises(ValueError) as error:
        get_fallback_chat_model()
    assert "sk-secret-value" not in str(error.value)
