from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class PolicyPassage(BaseModel):
    """One retrieved section of a restaurant policy document."""

    model_config = ConfigDict(extra="forbid")

    citation: str
    source: str
    section_id: str
    text: str
    score: Annotated[float, Field(ge=-1, le=1)]


class PolicySearch(BaseModel):
    """What search_restaurant_docs returns to the model."""

    model_config = ConfigDict(extra="forbid")

    found: bool
    passages: list[PolicyPassage]
    # The passages as plain text with their citations, for small models to copy from.
    summary: str
