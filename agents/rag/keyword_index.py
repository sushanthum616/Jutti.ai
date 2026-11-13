"""Keyword retrieval (BM25) over policy sections: no embedding model needed.

Sections are ranked with BM25, the classic search-engine formula: a section
scores higher when it contains the question's words, especially rare ones,
without rewarding long sections just for being long. Each hit's score is
the share of the question's informative words the section contains (0 to 1,
weighted by rarity), so a cutoff can drop sections that only match a word
or two by coincidence.

This is the first retrieval step. Vector search (embeddings) can replace or
join it behind the same PolicyIndex interface.
"""

import math
import re
from collections import Counter

from .index import Hit
from .loader import Section

# Words that say nothing about which policy is meant.
STOPWORDS = frozenset(
    """a about after an and any are as at be before by can could do does for from get
    have how i if in is it its me my of on or our policy policies procedure procedures
    restaurant rule rules should tell the their there this to us was we what when where
    which who why will with you your""".split()
)
_WORD = re.compile(r"[a-z0-9]+")
BM25_K1 = 1.5
BM25_B = 0.75
# Chosen from the retrieval eval (agents/evals/retrieval_eval.py): 17/18 answerable
# questions keep their section, 5/6 off-topic questions come back empty.
KEYWORD_MIN_SCORE = 0.3


def _fold(word: str) -> str:
    """Crude suffix folding so "closing", "closes" and "close" match."""
    for suffix in ("ing", "ed", "es"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    if word.endswith("s") and len(word) > 3 and not word.endswith("ss"):
        return word[:-1]
    if word.endswith("e") and len(word) > 3:
        return word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    # One-letter pieces (the "m" in "I'm", the "t" in "can't") carry no meaning.
    return [_fold(word) for word in _WORD.findall(text.casefold()) if len(word) > 1 and word not in STOPWORDS]


class KeywordIndex:
    min_score = KEYWORD_MIN_SCORE

    def __init__(self, sections: list[Section]):
        self.sections = sections
        self._docs = [Counter(tokenize(section.embedding_text)) for section in sections]
        self._lengths = [sum(doc.values()) for doc in self._docs]
        self._average_length = sum(self._lengths) / max(len(self._lengths), 1)
        document_frequency = Counter(term for doc in self._docs for term in doc)
        count = len(sections)
        self._idf = {
            term: math.log((count - n + 0.5) / (n + 0.5) + 1) for term, n in document_frequency.items()
        }
        # A question word no section contains still counts toward what was asked.
        self._unseen_weight = sum(self._idf.values()) / max(len(self._idf), 1)

    def _bm25(self, terms: set[str], position: int) -> float:
        doc, length = self._docs[position], self._lengths[position]
        score = 0.0
        for term in terms & doc.keys():
            frequency = doc[term]
            norm = BM25_K1 * (1 - BM25_B + BM25_B * length / self._average_length)
            score += self._idf[term] * frequency * (BM25_K1 + 1) / (frequency + norm)
        return score

    def search(self, query: str, k: int) -> list[Hit]:
        terms = set(tokenize(query))
        asked = sum(self._idf.get(term, self._unseen_weight) for term in terms)
        ranked = sorted(
            ((self._bm25(terms, position), position) for position in range(len(self.sections))),
            key=lambda pair: (-pair[0], pair[1]),
        )
        hits = []
        for bm25, position in ranked[:k]:
            if bm25 <= 0:
                break
            covered = sum(self._idf[term] for term in terms & self._docs[position].keys())
            hits.append(Hit(self.sections[position], round(covered / asked, 4)))
        return hits
