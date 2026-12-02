import os

from langchain_core.language_models.chat_models import BaseChatModel

from .ollama_provider import build_ollama_chat_model

# Reading an invoice photo: a cold vision model can take longer than a chat turn.
VISION_TIMEOUT_SECONDS = 90.0


def get_chat_model() -> BaseChatModel:
    """Return the configured chat model. LLM_PROVIDER selects the backend
    (currently only "ollama"); callers should depend on this function, never
    on a specific provider, so switching providers never touches agent logic.
    """
    provider = os.environ.get("LLM_PROVIDER", "ollama")
    if provider == "ollama":
        return build_ollama_chat_model()
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r}")


def get_vision_model() -> BaseChatModel:
    """The configured model for reading images (invoice photos): deterministic,
    thinking off, longer timeout. Same LLM_PROVIDER switch as get_chat_model."""
    provider = os.environ.get("LLM_PROVIDER", "ollama")
    if provider == "ollama":
        return build_ollama_chat_model(temperature=0, timeout=VISION_TIMEOUT_SECONDS, reasoning=False)
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r}")
