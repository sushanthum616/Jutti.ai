import os

from langchain_core.language_models.chat_models import BaseChatModel

from .ollama_provider import build_ollama_chat_model


def get_chat_model() -> BaseChatModel:
    """Return the configured chat model. LLM_PROVIDER selects the backend
    (currently only "ollama"); callers should depend on this function, never
    on a specific provider, so switching providers never touches agent logic.
    """
    provider = os.environ.get("LLM_PROVIDER", "ollama")
    if provider == "ollama":
        return build_ollama_chat_model()
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r}")
