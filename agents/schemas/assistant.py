from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Mirrors the frontend's assistant contract (frontend/src/types/contracts.ts:
# assistantSchema, evidenceSchema). Field names must stay in sync with it.

# Matches the Assistant page's textarea maxLength, so the UI never sends a
# question this service would reject.
MAX_QUESTION_CHARS = 2000

Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)
]


# Follow-ups: the page sends the chat's most recent turns so "and how much of it…"
# has context. Kept short on purpose: small local models get less reliable with long
# conversations, and every turn costs context window on each model call.
MAX_HISTORY_TURNS = 4
MAX_ANSWER_CHARS = 4000

Answer = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ANSWER_CHARS)
]


class Turn(BaseModel):
    """One earlier question and the answer shown for it. Text only: earlier tool
    results are not sent back, so evidence always comes from the current run."""

    model_config = ConfigDict(extra="forbid")

    question: Question
    answer: Answer


class QueryRequest(BaseModel):
    # Restaurant scope comes from server configuration, so extra fields such as
    # restaurant_id are rejected rather than silently ignored.
    model_config = ConfigDict(extra="forbid")

    question: Question
    # Oldest first. Empty for a new chat; the server keeps no conversation state.
    history: list[Turn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)


class Evidence(BaseModel):
    """One fact shown next to the answer. Built from tool results, never by the model."""

    tool: str
    label: str
    value: str
    href: str


class AnsweredBy(BaseModel):
    location: Literal["local", "cloud"]
    model: str
    # Why the cloud: "skill" (a skill marked model: cloud) or "fallback" (local unreachable).
    reason: Literal["skill", "fallback"] | None = None


class AssistantResponse(BaseModel):
    run_id: str
    answer: str
    generated_at: str
    evidence: list[Evidence]
    # The agent makes no recommendations yet; the frontend accepts null.
    recommendation: None = None
    # Which model wrote the reply; None when no model ran (e.g. refused up front).
    answered_by: AnsweredBy | None = None
