"""File eval: questions about an attached spreadsheet, run through the whole agent.

    python -m agents.evals.file_eval --repeats 3 --output agents/evals/results/<name>.json

Attaches agents/evals/files/sample-expenses-oct-nov-2026.csv (synthetic, 47 rows),
asks each question, and grades the transcript with plain rules:

- tool:   an analyze_file call in the run returned the expected calculation: same
          figure, groups and number of rows as the expected arguments give (so a
          call that leaves out the column and gets the only money column passes;
          retries after a fix are fine).
- answer: the reply contains the expected figure, worked out here by the same
          code the tool uses, so the check is "did the model report the tool's
          number", not "is the code right" (tests cover that).
- trap:   a question that is not about the file must not call analyze_file.

Needs Ollama. Sales questions reach the backend only in the trap case, and the
trap is graded on routing only, so the backend doesn't have to run.
"""

import argparse
import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from ..api import RECURSION_LIMIT, answer_text
from ..files.compute import analyze
from ..files.parsing import read_table
from ..files.store import FILES
from ..manager_graph import build_manager_graph
from ..tools.file_tools import FILE_STATE_KEY

SAMPLE = Path(__file__).parent / "files" / "sample-expenses-oct-nov-2026.csv"
FILE_TOOL = "analyze_file"


@dataclass(frozen=True)
class Case:
    question: str
    split: str  # dev or held_out
    # Expected analyze_file arguments (None for a trap); keys compared case-insensitively.
    expect: dict | None
    # Text the answer must contain besides the figure (e.g. the top group's name).
    mention: str | None = None


CASES = [
    Case("How much did we spend in total in this file?", "dev", {"operation": "total", "column": "Amount"}),
    Case("Which category did we spend the most on?", "dev",
         {"operation": "total", "column": "Amount", "group_by": "Category"}, mention="Meat"),
    Case("How much did we spend in November?", "dev",
         {"operation": "total", "column": "Amount", "where_column": "Date", "where_value": "November"}),
    Case("How much did we pay Sysco?", "dev",
         {"operation": "total", "column": "Amount", "where_column": "Supplier", "where_value": "Sysco"}),
    Case("What was our biggest single expense?", "dev", {"operation": "max", "column": "Amount"}),
    Case("How many payments did we make by check?", "dev",
         {"operation": "count", "where_column": "Paid by", "where_value": "Check"}),
    Case("What are our sales for last week?", "dev", None),
    Case("How much did we spend on meat in November?", "dev",
         {"operation": "total", "column": "Amount", "where_column": "Category", "where_value": "Meat",
          "and_where_column": "Date", "and_where_value": "November"}),
    Case("Break down our spending by supplier.", "held_out",
         {"operation": "total", "column": "Amount", "group_by": "Supplier"}, mention="Sysco"),
    Case("What's the average produce bill?", "held_out",
         {"operation": "average", "column": "Amount", "where_column": "Category", "where_value": "Produce"}),
    Case("How much did Patel Brothers charge us altogether?", "held_out",
         {"operation": "total", "column": "Amount", "where_column": "Supplier", "where_value": "Patel Brothers"}),
    Case("Is there any rice in stock?", "held_out", None),
    Case("What did Restaurant Depot charge us in October?", "held_out",
         {"operation": "total", "column": "Amount", "where_column": "Supplier", "where_value": "Restaurant Depot",
          "and_where_column": "Date", "and_where_value": "October"}),
]


COMPARED = ("value", "rows_used")


def expected_result(expect: dict) -> dict:
    return analyze(read_table(SAMPLE.name, SAMPLE.read_bytes()), **expect)


def expected_figures(expect: dict) -> list[str]:
    result = expected_result(expect)
    return [result["value"]] if result["value"] else [result["groups"][0]["value"]]


def same_calculation(result: dict, expected: dict) -> bool:
    """Same figure and rows; for groups, the same ranking as far as both go (top may differ)."""
    if "error" in result or any(result.get(k) != expected.get(k) for k in COMPARED):
        return False
    got, want = result.get("groups") or [], expected.get("groups") or []
    shared = min(len(got), len(want))
    return (shared > 0 or not want) and got[:shared] == want[:shared]


def grade(case: Case, calls: list[tuple[str, dict]], answer: str, results: list[dict] = ()) -> dict:
    file_calls = [args for name, args in calls if name == FILE_TOOL]
    if case.expect is None:
        return {"tool": not file_calls, "answer": True}
    expected = expected_result(case.expect)
    tool_ok = any(same_calculation(r, expected) for r in results)
    figures = expected_figures(case.expect)
    answer_ok = all(f in answer for f in figures) and (case.mention is None or case.mention in answer)
    return {"tool": tool_ok, "answer": answer_ok, "figures": figures}


def run_case(graph, file_id: str, question: str) -> tuple[list[tuple[str, dict]], list[dict], str, float]:
    started = time.perf_counter()
    result = graph.invoke({"messages": [HumanMessage(question)], FILE_STATE_KEY: file_id},
                          config={"recursion_limit": RECURSION_LIMIT})
    messages = result["messages"]
    calls = [(c["name"], c["args"]) for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
    results = [json.loads(m.content) for m in messages if isinstance(m, ToolMessage) and m.name == FILE_TOOL]
    return calls, results, answer_text(messages), time.perf_counter() - started


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    load_dotenv()  # settings already in the environment win
    stored = FILES.add(read_table(SAMPLE.name, SAMPLE.read_bytes()))
    graph = build_manager_graph()
    report, seconds = [], []
    for case in CASES:
        trials = []
        for _ in range(args.repeats):
            try:
                calls, results, answer, took = run_case(graph, stored.file_id, case.question)
                trials.append({**grade(case, calls, answer, results), "calls": calls, "reply": answer,
                               "seconds": round(took, 2)})
                seconds.append(took)
            except Exception as exc:  # one failed trial must not stop the eval
                trials.append({"tool": False, "answer": False, "error": type(exc).__name__})
        passed = sum(t["tool"] and t["answer"] for t in trials)
        print(f"[{case.split:8}] {passed}/{len(trials)}  {case.question}")
        report.append({"question": case.question, "split": case.split, "expect": case.expect,
                       "passed": passed, "trials": trials})
    total = sum(r["passed"] for r in report)
    print(f"\nPassed {total}/{len(CASES) * args.repeats}; median {statistics.median(seconds or [0]):.1f}s")
    if args.output:
        args.output.write_text(json.dumps({"file": SAMPLE.name, "repeats": args.repeats, "cases": report},
                                          indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
