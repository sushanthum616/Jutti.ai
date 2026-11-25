import pytest

from agents.llm.ollama_provider import DEFAULT_NUM_CTX, build_ollama_chat_model, context_window


def test_context_window_defaults_to_room_for_a_skill_run(monkeypatch):
    monkeypatch.delenv("OLLAMA_NUM_CTX", raising=False)

    assert context_window() == DEFAULT_NUM_CTX == 16384


def test_context_window_reads_the_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_NUM_CTX", "8192")

    assert context_window() == 8192


@pytest.mark.parametrize("value", ["lots", "100", "999999999", "-1"])
def test_bad_context_window_fails_loudly_at_startup(monkeypatch, value):
    monkeypatch.setenv("OLLAMA_NUM_CTX", value)

    with pytest.raises(ValueError, match="OLLAMA_NUM_CTX"):
        context_window()


def test_model_is_built_with_the_context_window(monkeypatch):
    monkeypatch.setenv("OLLAMA_NUM_CTX", "8192")

    model = build_ollama_chat_model()

    assert model.num_ctx == 8192
