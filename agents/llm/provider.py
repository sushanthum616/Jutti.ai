import os

from langchain_core.language_models.chat_models import BaseChatModel

from .ollama_provider import build_ollama_chat_model
from .openai_provider import build_openai_chat_model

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


def get_fallback_chat_model() -> BaseChatModel | None:
    """The cloud model used only when the local one can't be reached (failover.py),
    or None when CLOUD_FALLBACK is off (the default: nothing leaves the machine).

    When on, questions and the tool results they need (sales, stock, reviews)
    are sent to the cloud provider for the replies it writes.
    """
    setting = os.environ.get("CLOUD_FALLBACK", "off").strip().lower()
    if setting == "off":
        return None
    if setting != "on":
        raise ValueError(f"CLOUD_FALLBACK must be 'on' or 'off', not {setting!r}")
    return build_openai_chat_model()


def get_vision_model() -> BaseChatModel:
    """The configured model for reading images (invoice photos): deterministic,
    thinking off, longer timeout. Same LLM_PROVIDER switch as get_chat_model."""
    provider = os.environ.get("LLM_PROVIDER", "ollama")
    if provider == "ollama":
        return build_ollama_chat_model(temperature=0, timeout=VISION_TIMEOUT_SECONDS, reasoning=False)
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r}")
