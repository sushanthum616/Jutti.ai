"""The search interface the docs tool depends on.

The tool only needs "find the k sections most similar to this query". Keeping
that behind a small interface means the vector store and embedding model can
change (Chroma, another store; local or hosted embeddings) without touching
the tool, and tests can use a fake index.
"""

from dataclasses import dataclass
from typing import Protocol

from .loader import Section


@dataclass(frozen=True)
class Hit:
    section: Section
    # Relevance from 0 to 1, defined by the index (keyword coverage, or cosine
    # similarity for embeddings); compare only against that index's min_score.
    score: float


class PolicyIndex(Protocol):
    # Hits scoring below this are not relevant enough to quote.
    min_score: float

    def search(self, query: str, k: int) -> list[Hit]: ...


_index: PolicyIndex | None = None


def get_index() -> PolicyIndex:
    """The shared index, built on first use. Raises if it can't be built."""
    global _index
    if _index is None:
        # Keyword search for now; a vector store can join behind this interface.
        from .keyword_index import KeywordIndex
        from .loader import load_knowledge

        _index = KeywordIndex(load_knowledge())
    return _index
