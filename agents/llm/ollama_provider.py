import os

from langchain_ollama import ChatOllama

# Per model call. Long enough for a cold model load, short enough that a hung
# Ollama frees the request instead of holding a server thread forever.
MODEL_TIMEOUT_SECONDS = 30.0
# Tokens of conversation the model can see. Ollama's default is small and it
# silently drops the start of a longer conversation (the system prompt and the
# question), which left skill runs (skill steps + reviews + policy passages +
# tool definitions) with an empty final answer. Set explicitly; override with
# OLLAMA_NUM_CTX. Larger values use more memory on the machine running Ollama.
DEFAULT_MODEL = "qwen2.5:3b"
DEFAULT_NUM_CTX = 16384
MIN_NUM_CTX = 2048
MAX_NUM_CTX = 262144
# Keep the model loaded between questions (-1 = until Ollama stops). Ollama's own
# default unloads after 5 idle minutes, and the next question then waits for a
# ~20 s reload. Sent with every request, so it holds however the server was
# started. Override with OLLAMA_KEEP_ALIVE (e.g. "5m") to free memory.
DEFAULT_KEEP_ALIVE = -1


def context_window() -> int:
    raw = os.environ.get("OLLAMA_NUM_CTX", str(DEFAULT_NUM_CTX))
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if not MIN_NUM_CTX <= value <= MAX_NUM_CTX:
        raise ValueError(f"OLLAMA_NUM_CTX must be a whole number from {MIN_NUM_CTX} to {MAX_NUM_CTX}")
    return value


def keep_alive() -> int | str:
    raw = os.environ.get("OLLAMA_KEEP_ALIVE", "").strip()
    if not raw:
        return DEFAULT_KEEP_ALIVE
    return int(raw) if raw.lstrip("-").isdigit() else raw


def build_ollama_chat_model(
    temperature: float = 0.1,
    timeout: float = MODEL_TIMEOUT_SECONDS,
    reasoning: bool | None = None,
) -> ChatOllama:
    """reasoning=None leaves thinking to the model's default; False turns it off
    (faster, and reading an invoice needs no reasoning)."""
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    model = os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL)
    return ChatOllama(
        base_url=base_url,
        model=model,
        temperature=temperature,
        num_ctx=context_window(),
        reasoning=reasoning,
        keep_alive=keep_alive(),
        client_kwargs={"timeout": timeout},
    )
