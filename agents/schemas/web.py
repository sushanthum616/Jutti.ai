"""Web tool results (what the model sees) and the parts of Tavily's replies we read."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Trust = Literal["untrusted_web_content"]


# --- Tavily replies. Extra fields are ignored (Tavily adds fields over time), and
# each result is validated on its own so one bad item doesn't discard the rest.


class TavilyResult(BaseModel):
    title: str | None = None
    url: str
    content: str | None = None


class TavilySearchReply(BaseModel):
    results: list[Any]
    # Asked for with include_images: product photos for the query (url, description).
    images: list[Any] = []


class TavilyExtracted(BaseModel):
    url: str
    raw_content: str | None = None
    images: list[Any] = []


class TavilyExtractReply(BaseModel):
    results: list[Any]


# --- What the tools return to the model (strict)


class WebResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    url: str
    snippet: str


class WebSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Every web result says it is untrusted, so the label travels with the text.
    trust: Trust = "untrusted_web_content"
    notice: str
    query: str
    results: list[WebResult]
    summary: str


class WebPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trust: Trust = "untrusted_web_content"
    notice: str
    url: str
    text: str
    truncated: bool
