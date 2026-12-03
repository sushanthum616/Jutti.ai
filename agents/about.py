"""A fixed, accurate answer to "which AI are you, and is my data sent to the cloud?".

The model can't see its own configuration, so asked about it, qwen3.5:9b said "I
don't have access to information about my underlying model" and the cloud model
said it "can't confirm whether your data is sent to the cloud" (live QA
2026-12-03). Code answers instead, from the same settings the agent runs with, so
the answer stays true on any machine. Checked before the model runs, like the
code-request guard in manager_graph.py.
"""

import os
import re

from .llm.ollama_provider import DEFAULT_MODEL
from .tools.web_tools import API_KEY_SETTING as WEB_SEARCH_KEY_SETTING

ABOUT_PATTERNS = (
    # "Which AI model are you?", "What LLM is this?"
    re.compile(r"\b(which|what)\b.*\b(ai|llm|language model)\b", re.IGNORECASE),
    # "What model do you use?", "Which model runs this?"
    re.compile(r"\b(which|what)\b.*\bmodel\b.*\b(you|this|use|uses|run|runs|power|powers)\b", re.IGNORECASE),
    # "Are you ChatGPT?"
    re.compile(r"\bare you\b.*\b(chatgpt|gpt|openai|claude|gemini|llama|qwen)\b", re.IGNORECASE),
    # "Is my data sent to the cloud?", "Where is my data stored?", "Does our data leave this computer?"
    re.compile(r"\bdata\b.*\b(cloud|leave|leaves|sent|send|stored|store|shared|share|private|safe)\b", re.IGNORECASE),
    # "Is this private?"
    re.compile(r"\bis (this|it)\b.*\bprivate\b", re.IGNORECASE),
)


def is_about_question(question: str) -> bool:
    return any(pattern.search(question) for pattern in ABOUT_PATTERNS)


def _setting(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def about_reply() -> str:
    local = _setting("OLLAMA_MODEL") or DEFAULT_MODEL
    parts = [
        f"I'm JUTTI.AI's restaurant assistant. My answers come from {local}, an open model running "
        "locally through Ollama on the restaurant's own machine, so your sales, stock and orders are "
        "read and answered on that machine."
    ]
    cloud = _setting("OPENAI_MODEL")
    if _setting("CLOUD_FALLBACK", "off").lower() == "on" and cloud:
        parts.append(
            f"A cloud model ({cloud}) is used in two cases only: drafting replies to guest reviews, and as "
            "a backup when the local model can't be reached. Then the question and the data it needs are "
            "sent to it, and the answer is labelled as answered in the cloud."
        )
    else:
        parts.append("No cloud AI model is set up, so nothing is sent to a cloud AI.")
    if _setting(WEB_SEARCH_KEY_SETTING):
        parts.append(
            "Supplier price searches go to Tavily, a web search service, which receives only the search "
            "words and the web addresses to read, not your restaurant data."
        )
    parts.append("Every answer shows which model wrote it.")
    return " ".join(parts)
