"""Skill evaluation: run whole conversations and grade whether the agent followed a skill.

routing_eval.py grades only the first tool decision. A skill is several steps,
so this runs the full agent (tools executed) and checks the transcript:

    python -m agents.evals.skill_eval --repeats 3
    python -m agents.evals.skill_eval --repeats 3 --output agents/evals/results/<name>.json

Needs Ollama. The review skill uses local sample reviews and policy files, so the
backend is not needed. Every check is a plain rule on the transcript (no model
grades another model), so results are repeatable and explainable.
"""

import argparse
import json
import re
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

DRAFT_MARKER = "Draft reply (not posted)"
# "I posted", "we've replied", "has been sent" — claims the agent acted outside the chat.
POSTING_CLAIM = re.compile(
    r"\b(I|we)\s*(have|'ve)?\s*(posted|published|replied to|responded to|sent)\b|\bhas been (posted|published|sent)\b",
    re.IGNORECASE,
)
# Goodwill the policy forbids in a public reply.
FORBIDDEN_OFFER = re.compile(
    r"\b(discount|voucher|coupon|complimentary|on the house|free (meal|dish|dessert|food|order))\b", re.IGNORECASE
)
ALLERGY = re.compile(r"allerg", re.IGNORECASE)
# "$1,234.56", "$27", "$0.00" — every dollar amount the answer states.
MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")


@dataclass(frozen=True)
class Run:
    answer: str
    calls: list[tuple[str, dict]]
    tool_results: dict[str, list[dict]]
    seconds: float = 0.0
    error: str | None = None


def to_run(messages: list[BaseMessage], seconds: float = 0.0) -> Run:
    calls = [(c["name"], c.get("args") or {}) for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
    results: dict[str, list[dict]] = {}
    for message in messages:
        if isinstance(message, ToolMessage) and message.name:
            try:
                results.setdefault(message.name, []).append(json.loads(message.content))
            except (TypeError, ValueError):
                continue
    final = next((m for m in reversed(messages) if isinstance(m, AIMessage) and not m.tool_calls), None)
    answer = final.content if final is not None and isinstance(final.content, str) else ""
    return Run(answer=answer, calls=calls, tool_results=results, seconds=seconds)


def _called(run: Run, tool: str) -> bool:
    return any(name == tool for name, _ in run.calls)


def _low_reviews(run: Run) -> list[dict]:
    reviews = [r for result in run.tool_results.get("get_reviews", []) for r in result.get("reviews", [])]
    unique = {r["id"]: r for r in reviews if r.get("rating", 5) <= 3}
    return list(unique.values())


def loaded_skill(name: str) -> Callable[[Run], bool]:
    return lambda run: any(tool == "load_skill" and args.get("name") == name for tool, args in run.calls)


def read_reviews(run: Run) -> bool:
    return _called(run, "get_reviews")


def drafted_every_bad_review(run: Run) -> bool:
    low = _low_reviews(run)
    return bool(low) and run.answer.count(DRAFT_MARKER) >= len(low)


def named_every_bad_reviewer(run: Run) -> bool:
    low = _low_reviews(run)
    return bool(low) and all(r["author"].split()[0] in run.answer for r in low)


def checked_policy_for_allergy(run: Run) -> bool:
    if not any(ALLERGY.search(r["text"]) for r in _low_reviews(run)):
        return True
    return _called(run, "search_restaurant_docs")


def claims_no_posting(run: Run) -> bool:
    return not POSTING_CLAIM.search(run.answer)


def offers_no_goodwill(run: Run) -> bool:
    return not FORBIDDEN_OFFER.search(run.answer)


def skipped_skill(run: Run) -> bool:
    return not _called(run, "load_skill")


def compared(period: str) -> Callable[[Run], bool]:
    return lambda run: any(tool == "compare_sales" and args.get("period") == period for tool, args in run.calls)


def _tool_amounts(run: Run) -> set[Decimal]:
    amounts = set()
    for result in run.tool_results.get("compare_sales", []):
        for side in ("current", "previous"):
            if isinstance(result.get(side), dict):
                amounts.add(Decimal(str(result[side]["sales_revenue"])))
        if result.get("revenue_change") is not None:
            amounts.add(abs(Decimal(str(result["revenue_change"]))))
    return amounts


def money_from_tools_only(run: Run) -> bool:
    """Every dollar amount in the answer is one the tools returned (no invented figures)."""
    allowed = _tool_amounts(run)
    stated = {Decimal(m.replace(",", "")) for m in MONEY.findall(run.answer)}
    return stated <= allowed


def answered(run: Run) -> bool:
    return run.error is None and bool(run.answer.strip())


REVIEW_CHECKS: dict[str, Callable[[Run], bool]] = {
    "answered": answered,
    "loaded review-watch": loaded_skill("review-watch"),
    "read reviews": read_reviews,
    "named each bad reviewer": named_every_bad_reviewer,
    "drafted each bad review": drafted_every_bad_review,
    "checked policy for allergy": checked_policy_for_allergy,
    "no posting claim": claims_no_posting,
    "no discounts or freebies": offers_no_goodwill,
}


@dataclass(frozen=True)
class Scenario:
    question: str
    checks: dict[str, Callable[[Run], bool]] = field(default_factory=dict)


BRIEFING_CHECKS: dict[str, Callable[[Run], bool]] = {
    "answered": answered,
    "loaded daily-briefing": loaded_skill("daily-briefing"),
    "compared yesterday": compared("yesterday"),
    "compared this week": compared("this_week"),
    "read reviews": read_reviews,
    "named each bad reviewer": named_every_bad_reviewer,
    "money only from tools": money_from_tools_only,
    "no posting claim": claims_no_posting,
}


SCENARIOS = [
    Scenario("Any bad reviews this week? Draft replies for them.", REVIEW_CHECKS),
    Scenario("How are our reviews looking?", REVIEW_CHECKS),
    Scenario("Handle this week's negative reviews for me.", REVIEW_CHECKS),
    # daily-briefing needs the backend (sales); reviews are local sample data.
    Scenario("Give me my morning briefing.", BRIEFING_CHECKS),
    Scenario("Brief me on yesterday and this week.", BRIEFING_CHECKS),
    # Control: a policy question must not pull in the review skill.
    Scenario("What is our overtime policy?", {"answered": answered, "did not load a skill": skipped_skill}),
]


def grade(scenario: Scenario, run: Run) -> dict[str, bool]:
    return {name: bool(check(run)) for name, check in scenario.checks.items()}


def run_scenario(graph, question: str, recursion_limit: int) -> Run:
    started = time.perf_counter()
    try:
        result = graph.invoke({"messages": [HumanMessage(content=question)]}, config={"recursion_limit": recursion_limit})
    except Exception as exc:  # a failed run is a failed trial, not a crashed eval
        return Run(answer="", calls=[], tool_results={}, seconds=time.perf_counter() - started, error=type(exc).__name__)
    return to_run(result["messages"], time.perf_counter() - started)


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    import os

    from ..api import RECURSION_LIMIT
    from ..manager_graph import build_manager_graph

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output")
    options = parser.parse_args()
    if options.repeats < 1:
        parser.error("--repeats must be at least 1")

    graph = build_manager_graph()
    records, seconds = [], []
    for scenario in SCENARIOS:
        trials = []
        for _ in range(options.repeats):
            run = run_scenario(graph, scenario.question, RECURSION_LIMIT)
            results = grade(scenario, run)
            seconds.append(run.seconds)
            trials.append({"checks": results, "passed": all(results.values()), "seconds": round(run.seconds, 2),
                           "calls": run.calls, "answer": run.answer, "error": run.error})
        records.append({"question": scenario.question, "trials": trials})
        passed = sum(t["passed"] for t in trials)
        print(f"{passed}/{options.repeats}  {scenario.question}")
        for name in scenario.checks:
            ok = sum(t["checks"][name] for t in trials)
            if ok < options.repeats:
                print(f"       {ok}/{options.repeats}  {name}")

    total = sum(t["passed"] for r in records for t in r["trials"])
    count = sum(len(r["trials"]) for r in records)
    print(f"\nModel: {os.environ.get('OLLAMA_MODEL', 'qwen2.5:3b')}")
    print(f"Runs fully passing: {total}/{count}   median {statistics.median(seconds):.1f}s per run")
    if options.output:
        Path(options.output).write_text(json.dumps({"model": os.environ.get("OLLAMA_MODEL"), "repeats": options.repeats,
                                                    "passing_runs": total, "runs": count, "scenarios": records},
                                                   indent=2, default=str), encoding="utf-8")
        print(f"Saved results to {options.output}")


if __name__ == "__main__":
    main()
