"""Restaurant policy search (RAG), read-only.

Retrieval finds the policy sections most similar to the question. Only
sections above a similarity cutoff count; when none do, the result says no
policy covers the question, so the model has nothing to invent from.
"""

import logging

from langchain_core.tools import tool

from ..rag.index import Hit, PolicyIndex, get_index
from ..schemas.docs import PolicyPassage, PolicySearch
from .backend import invalid_request, unavailable

logger = logging.getLogger(__name__)

DATA_NAME = "Policy data"
TOP_K = 3
# Used only when an index doesn't set its own cutoff (see agents/evals/retrieval_eval.py).
MIN_SCORE = 0.5
MIN_QUERY_CHARS = 3
MAX_QUERY_CHARS = 300
NOT_COVERED = "No restaurant policy document covers this question, so there is no policy to quote."


def _passage(hit: Hit) -> PolicyPassage:
    return PolicyPassage(
        citation=hit.section.citation,
        source=hit.section.source,
        section_id=hit.section.id,
        text=hit.section.text,
        score=round(hit.score, 4),
    )


def search_docs_for(query: str | None, index: PolicyIndex | None = None) -> dict:
    query = (query or "").strip()
    if not MIN_QUERY_CHARS <= len(query) <= MAX_QUERY_CHARS:
        return invalid_request(
            f"query must be {MIN_QUERY_CHARS} to {MAX_QUERY_CHARS} characters, "
            "such as 'overtime policy' or 'closing checklist'."
        )
    try:
        index = index or get_index()
        hits = index.search(query, TOP_K)
    except Exception as exc:  # loading the documents or searching failed
        logger.warning("Policy search failed (%s)", type(exc).__name__)
        return unavailable(DATA_NAME, "the policy search could not be completed")

    cutoff = getattr(index, "min_score", MIN_SCORE)
    passages = [_passage(hit) for hit in hits if hit.score >= cutoff]
    if not passages:
        return PolicySearch(found=False, passages=[], summary=NOT_COVERED).model_dump()
    summary = "\n".join(
        ["Answer only from these restaurant policy passages."]
        + [f"[{p.citation}] {p.text}" for p in passages]
    )
    return PolicySearch(found=True, passages=passages, summary=summary).model_dump()


@tool(parse_docstring=True)
def search_restaurant_docs(query: str) -> dict:
    """Search the restaurant's policy documents: staff rules, overtime, breaks, opening and closing, food safety, allergens, cash handling, and stock receiving.

    Use this for questions about how the restaurant does things or what its rules are.
    It does not contain sales, stock or waste numbers.

    Args:
        query: What to look up, in a few words, such as "overtime pay" or "closing checklist".
    """
    return search_docs_for(query)
