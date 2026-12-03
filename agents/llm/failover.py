"""Local first; cloud when the local model can't be reached or a skill asks for it.

The 9B on the M5 answers every question. If Ollama is down, unreachable, hung
or missing the model, the same messages and the same tools go to the cloud
model instead, so the rules (tools, guards, evidence) don't change, only who
writes the reply. Every reply is tagged with who wrote it so the answer can say so.

After a local failure the local model is skipped for COOLDOWN_SECONDS: one
question makes several model calls, and each would otherwise wait for the
timeout again on a machine that is off.

Only connection-level failures fall back. Anything else (a bug in our code, a
bad tool schema) is raised, never hidden behind a different model.
"""

import logging
import time
from collections.abc import Callable, Sequence

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from openai import APIConnectionError
from langchain_core.messages import AIMessage, BaseMessage
from ollama import ResponseError

logger = logging.getLogger(__name__)

# What a down/unreachable/hung Ollama raises (httpx), or an Ollama error reply
# such as "model not found" (ResponseError).
LOCAL_FAILURES = (httpx.TransportError, ResponseError)
# What an unreachable cloud raises (no internet, DNS, timeout). APITimeoutError is a subclass.
CLOUD_UNREACHABLE = (APIConnectionError, httpx.TransportError)
COOLDOWN_SECONDS = 60.0
ANSWERED_BY = "answered_by"
LOCAL, CLOUD = "local", "cloud"


def model_name(model: BaseChatModel) -> str:
    """ChatOllama calls it `model`, ChatOpenAI `model_name`."""
    return str(getattr(model, "model_name", None) or getattr(model, "model", None) or "unknown")


def _plain_text(content: str | list) -> str:
    """OpenAI's Responses API returns content blocks (text, reasoning, function
    calls); Ollama returns a string. Keep only the text so every model's reply has
    one shape for the guards in manager_graph and for the answer."""
    if isinstance(content, str):
        return content
    return "".join(
        block if isinstance(block, str) else str(block.get("text", ""))
        for block in content
        if isinstance(block, str) or (isinstance(block, dict) and block.get("type") == "text")
    )


def _tagged(response: AIMessage, location: str, model: BaseChatModel, reason: str | None = None) -> AIMessage:
    response.content = _plain_text(response.content)
    tag = {"location": location, "model": model_name(model)}
    if reason:
        tag["reason"] = reason  # "skill": a cloud skill asked for it; "fallback": local unreachable
    response.response_metadata[ANSWERED_BY] = tag
    return response


class ModelFailover:
    def __init__(
        self,
        local: BaseChatModel,
        cloud: BaseChatModel | None,
        cooldown: float = COOLDOWN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.local, self.cloud = local, cloud
        self.cooldown, self.clock = cooldown, clock
        self._local_down_until = 0.0

    def invoke(self, messages: Sequence[BaseMessage], tools: Sequence, prefer_cloud: bool = False) -> AIMessage:
        """prefer_cloud: a loaded skill asked for the cloud model (skills `model: cloud`).
        Without a cloud model configured it still runs locally."""
        if self.cloud is None:
            return _tagged(self.local.bind_tools(tools).invoke(messages), LOCAL, self.local)
        if prefer_cloud:
            try:
                return _tagged(self.cloud.bind_tools(tools).invoke(messages), CLOUD, self.cloud, "skill")
            except CLOUD_UNREACHABLE as exc:
                # No internet (e.g. at the expo): the skill still runs, on the local model.
                logger.warning("Cloud model unreachable (%s); running the skill locally", type(exc).__name__)
        if self.clock() >= self._local_down_until:
            try:
                return _tagged(self.local.bind_tools(tools).invoke(messages), LOCAL, self.local)
            except LOCAL_FAILURES as exc:
                # Class name only: the message can include the host.
                logger.warning("Local model unavailable (%s); using the cloud model", type(exc).__name__)
                self._local_down_until = self.clock() + self.cooldown
        return _tagged(self.cloud.bind_tools(tools).invoke(messages), CLOUD, self.cloud, "fallback")


def answered_by(messages: Sequence[BaseMessage]) -> dict | None:
    """Who wrote this run's replies: the cloud model if any step used it, else the
    local one; None when no model ran (e.g. a request refused before the model)."""
    tags = [m.response_metadata[ANSWERED_BY] for m in messages
            if isinstance(m, AIMessage) and ANSWERED_BY in m.response_metadata]
    cloud = [tag for tag in tags if tag["location"] == CLOUD]
    return cloud[-1] if cloud else (tags[-1] if tags else None)
