import os

from langchain_ollama import ChatOllama


def build_ollama_chat_model(temperature: float = 0.1) -> ChatOllama:
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
    return ChatOllama(base_url=base_url, model=model, temperature=temperature)
