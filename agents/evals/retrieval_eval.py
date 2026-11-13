"""Retrieval evaluation: does policy search find the right section?

No chat model is involved. Each question is labeled with the section that
answers it (or with None when no policy covers it). Reports:

- hit@1 / hit@3: the right section is ranked first / in the top 3
- at a score cutoff, how many answerable questions keep their section
  (recall) and how many off-topic questions are correctly left empty

Run from the repository root:

    python -m agents.evals.retrieval_eval
    python -m agents.evals.retrieval_eval --output agents/evals/results/<name>.json
"""

import argparse
import json
from dataclasses import dataclass

from ..rag.keyword_index import KEYWORD_MIN_SCORE, KeywordIndex
from ..rag.loader import load_knowledge
from ..tools.docs_tools import TOP_K


@dataclass(frozen=True)
class RetrievalCase:
    question: str
    # The section id that answers it, or None when no policy should match.
    expected: str | None


CASES = [
    RetrievalCase("What is our overtime policy?", "staff-handbook#overtime"),
    RetrievalCase("How much extra do we pay for working more than 40 hours?", "staff-handbook#overtime"),
    RetrievalCase("How long is a meal break?", "staff-handbook#breaks-and-meals"),
    RetrievalCase("When is the weekly schedule posted?", "staff-handbook#shifts-and-scheduling"),
    RetrievalCase("What should I do if I'm sick and can't come in?", "staff-handbook#time-off-and-sick-leave"),
    RetrievalCase("What happens if someone is late three times?", "staff-handbook#lateness-and-no-shows"),
    RetrievalCase("What shoes do staff need to wear?", "staff-handbook#uniform-and-appearance"),
    RetrievalCase("What is the closing procedure?", "opening-and-closing#closing-checklist"),
    RetrievalCase("What should the manager do when opening in the morning?", "opening-and-closing#opening-checklist"),
    RetrievalCase("In what order do we turn off the kitchen equipment?", "opening-and-closing#equipment-shutdown"),
    RetrievalCase("How do we handle a guest's food allergy?", "food-safety#allergen-handling"),
    RetrievalCase("What temperature should the cooler be kept at?", "food-safety#temperature-control"),
    RetrievalCase("How long should staff wash their hands?", "food-safety#handwashing"),
    RetrievalCase("Who can approve a refund?", "cash-handling#refunds-voids-and-comps"),
    RetrievalCase("How are cash tips split?", "cash-handling#tips"),
    RetrievalCase("What if the cash count is off by more than $20?", "cash-handling#cash-discrepancies"),
    RetrievalCase("How do we record food that gets thrown away?", "stock-and-waste#logging-waste"),
    RetrievalCase("What do we check when a delivery arrives?", "stock-and-waste#receiving-deliveries"),
    # No policy covers these: search should come back empty.
    RetrievalCase("What's the weather like today?", None),
    RetrievalCase("How much did we sell yesterday?", None),
    RetrievalCase("Who won the game last night?", None),
    RetrievalCase("What is the capital of France?", None),
    RetrievalCase("Can you recommend a good movie?", None),
    RetrievalCase("How much rice do we have in stock?", None),
]


def evaluate(index, cases=CASES, cutoff: float = KEYWORD_MIN_SCORE, k: int = TOP_K) -> dict:
    rows = []
    for case in cases:
        hits = index.search(case.question, k)
        ids = [hit.section.id for hit in hits]
        kept = [hit.section.id for hit in hits if hit.score >= cutoff]
        rows.append({
            "question": case.question,
            "expected": case.expected,
            "top": [{"id": hit.section.id, "score": hit.score} for hit in hits],
            "hit_at_1": case.expected is not None and ids[:1] == [case.expected],
            "hit_at_3": case.expected is not None and case.expected in ids[:3],
            "kept_correct": case.expected in kept if case.expected else not kept,
        })
    answerable = [row for row in rows if row["expected"]]
    off_topic = [row for row in rows if not row["expected"]]
    return {
        "cutoff": cutoff,
        "hit_at_1": sum(row["hit_at_1"] for row in answerable),
        "hit_at_3": sum(row["hit_at_3"] for row in answerable),
        "answerable": len(answerable),
        "answerable_kept": sum(row["kept_correct"] for row in answerable),
        "off_topic_empty": sum(row["kept_correct"] for row in off_topic),
        "off_topic": len(off_topic),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cutoff", type=float, default=KEYWORD_MIN_SCORE)
    parser.add_argument("--output")
    args = parser.parse_args()

    result = evaluate(KeywordIndex(load_knowledge()), cutoff=args.cutoff)
    for row in result["rows"]:
        mark = "PASS" if row["kept_correct"] else "FAIL"
        top = ", ".join(f"{hit['id']} {hit['score']:.2f}" for hit in row["top"]) or "(none)"
        print(f"{mark}  {row['question']}\n      expected {row['expected']}\n      got      {top}")
    n = result["answerable"]
    print(f"\nRetriever: keyword (BM25)   cutoff {result['cutoff']}")
    print(f"hit@1 {result['hit_at_1']}/{n}   hit@3 {result['hit_at_3']}/{n}")
    print(f"answerable kept at cutoff: {result['answerable_kept']}/{n}")
    print(f"off-topic left empty:      {result['off_topic_empty']}/{result['off_topic']}")
    if args.output:
        with open(args.output, "w", encoding="utf-8") as file:
            json.dump(result, file, indent=2)
        print(f"Saved to {args.output}")


if __name__ == "__main__":
    main()
