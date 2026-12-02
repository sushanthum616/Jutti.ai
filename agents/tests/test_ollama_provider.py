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


def test_model_stays_loaded_by_default(monkeypatch):
    # The rehearsal found the 9B unloading after 5 idle minutes: the next visitor
    # waited ~20 s for a reload. -1 asks Ollama to keep it loaded, however the
    # server was started.
    monkeypatch.delenv("OLLAMA_KEEP_ALIVE", raising=False)

    assert build_ollama_chat_model().keep_alive == -1


def test_keep_alive_can_be_overridden(monkeypatch):
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "5m")  # e.g. an 8 GB laptop that needs its memory back

    assert build_ollama_chat_model().keep_alive == "5m"
