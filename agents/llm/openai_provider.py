import os

from langchain_openai import ChatOpenAI

# A cloud call that takes longer than this is treated as failed. One retry for
# a dropped connection; more would keep the manager waiting.
CLOUD_TIMEOUT_SECONDS = 30.0
CLOUD_MAX_RETRIES = 1


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        # Names only, never values: this message can reach logs.
        raise ValueError(f"CLOUD_FALLBACK=on needs {name} in the environment (.env)")
    return value


def build_openai_chat_model() -> ChatOpenAI:
    """OPENAI_MODEL is required on purpose: model names change, so the team picks
    one (and its price) explicitly instead of inheriting a default. No temperature:
    newer (reasoning) models accept only their default and reject the call otherwise."""
    return ChatOpenAI(
        model=_required("OPENAI_MODEL"),
        api_key=_required("OPENAI_API_KEY"),
        timeout=CLOUD_TIMEOUT_SECONDS,
        max_retries=CLOUD_MAX_RETRIES,
    )
