from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

# Mirrors the frontend's assistant contract (frontend/src/types/contracts.ts:
# assistantSchema, evidenceSchema). Field names must stay in sync with it.

# Matches the Assistant page's textarea maxLength, so the UI never sends a
# question this service would reject.
MAX_QUESTION_CHARS = 2000

Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)
]


class QueryRequest(BaseModel):
    # Restaurant scope comes from server configuration, so extra fields such as
    # restaurant_id are rejected rather than silently ignored.
    model_config = ConfigDict(extra="forbid")

    question: Question


class Evidence(BaseModel):
    """One fact shown next to the answer. Built from tool results, never by the model."""

    tool: str
    label: str
    value: str
    href: str


class AssistantResponse(BaseModel):
    run_id: str
    answer: str
    generated_at: str
    evidence: list[Evidence]
    # The agent makes no recommendations yet; the frontend accepts null.
    recommendation: None = None
