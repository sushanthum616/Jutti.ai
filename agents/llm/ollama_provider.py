import os

from langchain_ollama import ChatOllama

# Per model call. Long enough for a cold model load, short enough that a hung
# Ollama frees the request instead of holding a server thread forever.
MODEL_TIMEOUT_SECONDS = 30.0


def build_ollama_chat_model(temperature: float = 0.1) -> ChatOllama:
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
    return ChatOllama(
        base_url=base_url,
        model=model,
        temperature=temperature,
        client_kwargs={"timeout": MODEL_TIMEOUT_SECONDS},
    )
