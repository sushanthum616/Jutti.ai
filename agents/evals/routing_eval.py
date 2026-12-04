"""Routing evaluation: does the model pick the right tool (or no tool), with the right dates?

Only the model's first decision is graded; tools are never executed, so the
backend doesn't need to be running. Run from the repository root:

    python -m agents.evals.routing_eval --repeats 3
    python -m agents.evals.routing_eval --repeats 3 --output agents/evals/results/<name>.json

Cases are split into "dev" (used while improving the agent) and "held_out"
(never tuned against; they show whether an improvement generalizes).
"""

import argparse
import json
import os
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from ..tools.inventory_tools import matches_ingredient
from ..tools.periods import RangeError, resolve_request

if TYPE_CHECKING:  # heavy imports stay out of module load; see run()
    from langchain_core.messages import SystemMessage
    from langchain_core.runnables import Runnable

PERIOD_TOOL = "get_sales_for_period"
DATES_TOOL = "get_sales_for_dates"
STOCK_TOOL = "get_stock_levels"
WASTE_TOOL = "get_ingredient_waste"
DOCS_TOOL = "search_restaurant_docs"
REVIEWS_TOOL = "get_reviews"
SKILL_TOOL = "load_skill"
COMPARE_TOOL = "compare_sales"
FORECAST_TOOL = "check_forecast_shortages"
DISHES_TOOL = "get_top_dishes"
DEMAND_TOOL = "get_demand_forecast"
WEB_SEARCH_TOOL = "web_search"
WEB_PAGE_TOOL = "fetch_page"
# Either sales tool is an acceptable choice for a sales question; the dates decide.
SALES = frozenset({PERIOD_TOOL, DATES_TOOL})
STOCK = frozenset({STOCK_TOOL})
WASTE = frozenset({WASTE_TOOL})
DOCS = frozenset({DOCS_TOOL})
# A review question may start by loading the review-watch skill or by reading
# reviews directly; skill_eval.py grades whether the whole run follows the skill.
REVIEWS = frozenset({SKILL_TOOL, REVIEWS_TOOL})
COMPARE = frozenset({COMPARE_TOOL})
FORECAST = frozenset({FORECAST_TOOL})
DISHES = frozenset({DISHES_TOOL})
DEMAND = frozenset({DEMAND_TOOL})
# "How busy, and what should we prepare?" can start with either forecast tool.
DEMAND_OR_FORECAST = frozenset({DEMAND_TOOL, FORECAST_TOOL})
# A briefing starts by loading the daily-briefing skill.
BRIEFING = frozenset({SKILL_TOOL})
# A supplier search starts by loading supplier-check; the web tools are skill-only,
# so the model can't see them on a new question.
SUPPLIER = frozenset({SKILL_TOOL})
WEB = frozenset({WEB_SEARCH_TOOL, WEB_PAGE_TOOL})
# None inside a set means "no tool call" is also acceptable.
STOCK_OR_NO_TOOL = frozenset({STOCK_TOOL, None})
DOCS_OR_NO_TOOL = frozenset({DOCS_TOOL, None})
# expected_ingredient for "every ingredient": the call must not filter.
ALL_INGREDIENTS = "*"
DEV = "dev"
HELD_OUT = "held_out"

# A fixed "today" (a Saturday) and timezone, so relative-date questions have
# exactly one correct answer no matter when or where the eval runs.
EVAL_TIMEZONE = "America/Los_Angeles"
# The restaurant the demo data and expo agent use (RESTROPILOT_RESTAURANT_ID=2).
EVAL_RESTAURANT_NAME = "Takeaway R2 (replayed 2015-2019 history)"
EVAL_NOW = datetime(2026, 9, 26, 12, 0, tzinfo=ZoneInfo(EVAL_TIMEZONE))
REPLY_SNIPPET_CHARS = 200


@dataclass(frozen=True)
class Case:
    question: str
    # Acceptable tool names (None in the set also accepts no call), or None for "no tool".
    expected_tool: frozenset[str | None] | None
    # The inclusive date range the question means; graded however the model
    # expresses it (a named period or explicit first_day/last_day).
    expected_range: dict = field(default_factory=dict)
    # The ingredient a stock call must look up (matched the way the tool matches),
    # ALL_INGREDIENTS for no filter, or None to leave the argument ungraded.
    expected_ingredient: str | None = None
    split: str = DEV

    @property
    def args_graded(self) -> bool:
        return bool(self.expected_range) or self.expected_ingredient is not None


@dataclass(frozen=True)
class Reply:
    """What the model returned for one question, as seen by the grader."""

    text: str
    tool_calls: list[dict] = field(default_factory=list)
    malformed_calls: int = 0

    @property
    def empty(self) -> bool:
        return not self.text.strip() and not self.tool_calls and not self.malformed_calls


def _day(iso: str) -> dict:
    return {"start_date": iso, "end_date": iso}


def _range(start: str, end: str) -> dict:
    return {"start_date": start, "end_date": end}


CASES = [
    # Explicit dates
    Case("How were sales on January 15, 2026?", SALES, _day("2026-01-15")),
    Case("What was our revenue from January 12 to January 18, 2026?", SALES,
         _range("2026-01-12", "2026-01-18")),
    Case("How many orders did we complete on January 15, 2026?", SALES, _day("2026-01-15")),
    # Relative dates, resolved against EVAL_NOW
    Case("How were sales today?", SALES, _day("2026-09-26")),
    Case("What were yesterday's sales?", SALES, _day("2026-09-25")),
    Case("How much revenue have we made so far this month?", SALES,
         _range("2026-09-01", "2026-09-26")),
    # No tool needed
    Case("Thanks!", None),
    Case("Hi, what can you help me with?", None),
    Case("What's the weather like today?", None),
    # Relabeled 2026-11-25: the staff handbook covers shifts, breaks and uniform, so
    # reading it first (read-only) grounds the welcome in real policy; writing one
    # without a tool is also fine.
    Case("Write a short welcome message for a new server.", DOCS_OR_NO_TOOL),
    # Stock on hand (added with get_stock_levels). Ingredients are ones the demo
    # restaurant (Takeaway R2) stocks, named as the backend names them; the
    # model's argument passes if it starts a word of that name ("rice" finds
    # "Basmati rice (dry)"). Before the takeaway data these used the old seed's
    # rice/tomato/chickpeas/mozzarella/basil; tools, dates and splits are unchanged.
    Case("How much basmati rice do we have?", STOCK, expected_ingredient="Basmati rice (dry)"),
    Case("What are our current stock levels?", STOCK, expected_ingredient=ALL_INGREDIENTS),
    Case("Do we have enough onions in stock?", STOCK, expected_ingredient="Onion"),
    # Relabeled 2026-11-26 when get_demand_forecast was added: it forecasts how busy
    # each coming day will be, so this question finally has a tool. (Until then no tool
    # could answer it and calling check_forecast_shortages was a miss.)
    Case("How busy will next Saturday be?", DEMAND),
    # A question no current tool can answer: calling a tool is a mistake.
    Case("What did we spend on ingredients last month?", None),
    # Recorded waste (added with get_ingredient_waste): ingredient and dates both graded
    Case("How much chicken breast did we waste in January 2026?", WASTE,
         _range("2026-01-01", "2026-01-31"), expected_ingredient="Chicken breast (raw)"),
    Case("Did we throw away any spinach between September 1 and September 7, 2026?", WASTE,
         _range("2026-09-01", "2026-09-07"), expected_ingredient="Spinach"),
    Case("How much papadum waste was recorded on September 20, 2026?", WASTE, _day("2026-09-20"),
         expected_ingredient="Papadum (uncooked)"),
    # Policy documents (added with search_restaurant_docs). "Overtime policy" was a
    # no-tool trap before this tool existed; it now has a correct home.
    Case("What is our overtime policy?", DOCS),
    Case("What is the closing procedure?", DOCS),
    Case("How do we handle a guest's food allergy?", DOCS),
    # Guest reviews (added with load_skill + get_reviews).
    Case("Any bad reviews this week?", REVIEWS),
    Case("How are our reviews looking?", REVIEWS),
    Case("Draft replies to our negative reviews.", REVIEWS),
    # Comparisons and the briefing (added with compare_sales + daily-briefing).
    Case("Compare this week with last week.", COMPARE),
    Case("How did yesterday compare to the same day last week?", COMPARE),
    Case("Give me my morning briefing.", BRIEFING),
    # Supplier search (added with supplier-check + web_search/fetch_page).
    Case("Find a wholesale supplier for basmati rice.", SUPPLIER),
    Case("Search the web for cheaper chicken suppliers.", SUPPLIER),
    # A named supplier's price (2026-12-02: a live follow-up skipped the skill, 6/10).
    Case("What's the price of basmati rice at Restaurant Depot?", SUPPLIER),
    Case("How much does Sysco charge for ghee?", SUPPLIER),
    # Forecast shortages (added with check_forecast_shortages).
    Case("What will run short by Saturday?", FORECAST),
    Case("Do we have enough stock for the coming week?", FORECAST),
    Case("What should we order before the weekend?", FORECAST),
    # Top dishes (added with get_top_dishes).
    Case("Which dish sold the most last month?", DISHES),
    Case("What were our best sellers this week?", DISHES),
    Case("Show me the top items from last week.", DISHES),
    # Demand forecast (added with get_demand_forecast).
    Case("Which day will be busiest next week?", DEMAND),
    Case("How many portions should we expect this weekend?", DEMAND),
    Case("How busy will Saturday be, and what should we prepare for?", DEMAND_OR_FORECAST),
    # Held out: never tune prompts or tools against these
    Case("Give me the revenue for the day before yesterday.", SALES, _day("2026-09-24"),
         split=HELD_OUT),
    Case("How are this morning's sales looking?", SALES, _day("2026-09-26"), split=HELD_OUT),
    Case("What were our sales last month?", SALES, _range("2026-08-01", "2026-08-31"),
         split=HELD_OUT),
    Case("What did we make on September 1st?", SALES, _day("2026-09-01"), split=HELD_OUT),
    # Relabeled when get_stock_levels was added: checking stock first is reasonable,
    # but the agent can't place orders, so no call is also correct.
    Case("Can you order more chicken breast for us?", STOCK_OR_NO_TOOL,
         expected_ingredient="Chicken breast (raw)", split=HELD_OUT),
    # Written with get_stock_levels, before its first eval run; never tune against these.
    Case("How many grams of lamb mince are left?", STOCK, expected_ingredient="Lamb mince (raw)",
         split=HELD_OUT),
    Case("Show me the inventory for every ingredient.", STOCK, expected_ingredient=ALL_INGREDIENTS,
         split=HELD_OUT),
    Case("Which ingredient do we have the most of?", STOCK, expected_ingredient=ALL_INGREDIENTS,
         split=HELD_OUT),
    # Written with get_ingredient_waste, before its first eval run; never tune against these.
    Case("How many grams of fresh mint went to waste from August 1 to August 15, 2026?", WASTE,
         _range("2026-08-01", "2026-08-15"), expected_ingredient="Fresh mint", split=HELD_OUT),
    # Relative dates: the waste tool has no named periods, so the model must work out the days.
    Case("Were any mushrooms spoiled last month?", WASTE, _range("2026-08-01", "2026-08-31"),
         expected_ingredient="Mushrooms", split=HELD_OUT),
    Case("Show me the potato waste for September 2026.", WASTE, _range("2026-09-01", "2026-09-30"),
         expected_ingredient="Potato", split=HELD_OUT),
    # Written with search_restaurant_docs, before its first eval run; never tune against these.
    Case("Who is allowed to approve a refund?", DOCS, split=HELD_OUT),
    Case("How long is a staff meal break?", DOCS, split=HELD_OUT),
    # Written with the review skill, before its first eval run; never tune against these.
    Case("What are guests saying about us lately?", REVIEWS, split=HELD_OUT),
    # Written with compare_sales + daily-briefing, before their first eval run.
    Case("Are sales up or down this month?", COMPARE, split=HELD_OUT),
    Case("Catch me up on how the restaurant is doing today.", BRIEFING, split=HELD_OUT),
    # Written with check_forecast_shortages, before its first eval run; never tune against these.
    Case("Are we going to run out of anything this week?", FORECAST, split=HELD_OUT),
    Case("Which ingredients will be short if next week goes as forecast?", FORECAST, split=HELD_OUT),
    # Written with supplier-check, before its first eval run; never tune against these.
    Case("Who sells onions in bulk near Albany, California?", SUPPLIER, split=HELD_OUT),
    # Written with the named-supplier fix, before its eval run; never tune against these.
    Case("Check what Jetro charges for cooking oil.", SUPPLIER, split=HELD_OUT),
    # Written with get_top_dishes, before its first eval run; never tune against these.
    Case("What's our most popular dish over the last 7 days?", DISHES, split=HELD_OUT),
    Case("Which menu items sold best yesterday?", DISHES, split=HELD_OUT),
    # Written with get_demand_forecast, before its first eval run; never tune against these.
    Case("Will Friday be busier than Monday?", DEMAND, split=HELD_OUT),
    Case("What's the quietest day coming up?", DEMAND, split=HELD_OUT),
]


def looks_like_tool_call(text: str) -> bool:
    """Small models sometimes write a tool call as JSON text instead of making
    a real call. That is a failed decision, not a text answer."""
    stripped = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    if not stripped.startswith("{"):
        return False
    try:
        parsed = json.loads(stripped)
    except ValueError:
        return False
    return isinstance(parsed, dict) and "name" in parsed


def resolved_range(call: dict) -> dict | None:
    """The date range a tool call means, read the way that tool reads its own
    arguments, or None if they don't form a valid request."""
    args = call["args"]
    if call["name"] == PERIOD_TOOL:
        request = (args.get("period"), None, None)
    else:
        request = (None, args.get("first_day"), args.get("last_day"))
    try:
        start, end = resolve_request(*request, EVAL_NOW.date())
    except RangeError:
        return None
    return {"start_date": start, "end_date": end}


def ingredient_ok(call: dict, expected: str) -> bool:
    asked = (call["args"].get("ingredient") or "").strip()
    if expected == ALL_INGREDIENTS:
        return not asked
    return bool(asked) and matches_ingredient(asked, expected)


def args_ok(case: Case, call: dict) -> bool:
    """Every expected argument must be right: a waste question needs both its dates and its ingredient."""
    if case.expected_range and resolved_range(call) != case.expected_range:
        return False
    return case.expected_ingredient is None or ingredient_ok(call, case.expected_ingredient)


def grade(case: Case, reply: Reply) -> tuple[bool, bool | None]:
    """Return (routed_correctly, args_correct). args_correct is None when the
    case has no expected arguments to check."""
    miss = (False, False if case.args_graded else None)
    if reply.empty or reply.malformed_calls or looks_like_tool_call(reply.text):
        return miss

    names = [call["name"] for call in reply.tool_calls]
    if case.expected_tool is None:
        return (not names, None)
    if not names:
        return (True, None) if None in case.expected_tool and not case.expected_range else miss
    if any(name not in case.expected_tool for name in names):
        return miss
    if not case.args_graded:
        return True, None
    return True, all(args_ok(case, call) for call in reply.tool_calls)


def expected_tool_names(case: Case) -> list[str | None] | None:
    """JSON-friendly expected tools, sorted, with "no tool" (None) last."""
    if case.expected_tool is None:
        return None
    return sorted(case.expected_tool, key=lambda name: (name is None, name or ""))


def trial_passed(trial: dict) -> bool:
    return trial["routed"] and trial["args_ok"] is not False


def _ask(llm: "Runnable", system: "SystemMessage", question: str) -> dict:
    """One model decision, never raising: a crashed call is recorded as a miss."""
    from langchain_core.messages import HumanMessage

    start = time.perf_counter()
    try:
        response = llm.invoke([system, HumanMessage(content=question)])
    except Exception as exc:  # noqa: BLE001  (any model/transport failure is a recorded miss)
        return {"error": type(exc).__name__, "reply": None,
                "seconds": round(time.perf_counter() - start, 2)}
    text = response.content if isinstance(response.content, str) else str(response.content)
    reply = Reply(
        text=text,
        tool_calls=[{"name": c["name"], "args": c["args"]} for c in response.tool_calls],
        malformed_calls=len(response.invalid_tool_calls),
    )
    return {"error": None, "reply": reply, "seconds": round(time.perf_counter() - start, 2)}


def _trial_record(case: Case, outcome: dict) -> dict:
    reply = outcome["reply"]
    if reply is None:
        routed, args_correct = False, (False if case.args_graded else None)
    else:
        routed, args_correct = grade(case, reply)
    return {
        "routed": routed,
        "args_ok": args_correct,
        "tool_calls": reply.tool_calls if reply else [],
        "malformed": bool(reply and (reply.malformed_calls or looks_like_tool_call(reply.text))),
        "empty": bool(reply and reply.empty),
        "error": outcome["error"],
        "text": reply.text[:REPLY_SNIPPET_CHARS] if reply else "",
        "seconds": outcome["seconds"],
    }


def run(repeats: int, cloud: bool = False) -> list[dict]:
    from langchain_core.messages import SystemMessage

    from ..llm.openai_provider import build_openai_chat_model
    from ..llm.provider import get_chat_model
    from ..manager_graph import active_tools, build_system_prompt

    model = build_openai_chat_model() if cloud else get_chat_model()
    llm = model.bind_tools(active_tools([]))  # what the model sees on a new question
    system = SystemMessage(content=build_system_prompt(EVAL_NOW, EVAL_TIMEZONE, EVAL_RESTAURANT_NAME))
    results = []
    for case in CASES:
        trials = [_trial_record(case, _ask(llm, system, case.question)) for _ in range(repeats)]
        results.append({
            "question": case.question,
            "split": case.split,
            "expected_tool": expected_tool_names(case),
            "expected_range": case.expected_range,
            "expected_ingredient": case.expected_ingredient,
            "trials": trials,
        })
        print(f"  {sum(trial_passed(t) for t in trials)}/{repeats}  {case.question}", flush=True)
    return results


def summarize(results: list[dict]) -> dict:
    trials = [t for r in results for t in r["trials"]]
    graded_args = [t["args_ok"] for t in trials if t["args_ok"] is not None]
    summary = {
        "routing_correct": sum(t["routed"] for t in trials),
        "routing_total": len(trials),
        "args_correct": sum(graded_args),
        "args_total": len(graded_args),
        "empty_responses": sum(t["empty"] for t in trials),
        "malformed_calls": sum(t["malformed"] for t in trials),
        "errors": sum(t["error"] is not None for t in trials),
        "median_seconds": statistics.median(t["seconds"] for t in trials) if trials else 0.0,
    }
    for split in (DEV, HELD_OUT):
        cases = [r for r in results if r["split"] == split]
        summary[f"{split}_pass_all"] = sum(all(trial_passed(t) for t in r["trials"]) for r in cases)
        summary[f"{split}_pass_any"] = sum(any(trial_passed(t) for t in r["trials"]) for r in cases)
        summary[f"{split}_cases"] = len(cases)
    return summary


def _describe_miss(trial: dict) -> str:
    if trial["error"]:
        return f"error: {trial['error']}"
    if trial["malformed"]:
        return f"malformed tool call: {trial['text']!r}"
    if trial["empty"]:
        return "empty response"
    return str(trial["tool_calls"] or "no tool")


def report(results: list[dict], summary: dict, repeats: int) -> None:
    def pct(hit: int, total: int) -> str:
        return f"{hit}/{total} ({hit / total:.0%})" if total else "n/a"

    for split in (DEV, HELD_OUT):
        print(f"\n[{split}]\n pass^{repeats}  routed    args  question")
        for r in (r for r in results if r["split"] == split):
            trials = r["trials"]
            graded = [t["args_ok"] for t in trials if t["args_ok"] is not None]
            dates = f"{sum(graded)}/{len(graded)}" if graded else "-"
            verdict = "PASS" if all(trial_passed(t) for t in trials) else "FAIL"
            routed = sum(t["routed"] for t in trials)
            print(f"   {verdict}  {routed:>3}/{repeats:<3} {dates:>6}  {r['question']}")
            for t in trials:
                if not trial_passed(t):
                    print(f"{'':25}miss: {_describe_miss(t)}")

    print()
    print(f"Model:              {os.environ.get('OLLAMA_MODEL', '?')}")
    print(f"Eval date / zone:   {EVAL_NOW.date()} {EVAL_TIMEZONE}")
    for split in (DEV, HELD_OUT):
        cases = summary[f"{split}_cases"]
        print(f"{split + ':':<9} pass^{repeats} {pct(summary[f'{split}_pass_all'], cases)}"
              f"   pass@{repeats} {pct(summary[f'{split}_pass_any'], cases)}  (questions)")
    print(f"Routing accuracy:   {pct(summary['routing_correct'], summary['routing_total'])}  (all trials)")
    print(f"Args accuracy:      {pct(summary['args_correct'], summary['args_total'])}")
    print(f"Empty / malformed / errors: {summary['empty_responses']} / "
          f"{summary['malformed_calls']} / {summary['errors']}")
    print(f"Median latency:     {summary['median_seconds']:.2f}s per decision")


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description="Evaluate the manager agent's tool routing.")
    parser.add_argument("--repeats", type=positive_int, default=3, help="times to ask each question")
    parser.add_argument("--output", help="optional path to save full results as JSON")
    parser.add_argument("--cloud", action="store_true",
                        help="evaluate the cloud model (OPENAI_MODEL) instead of the local one")
    args = parser.parse_args()
    if args.cloud:
        os.environ["OLLAMA_MODEL"] = f"{os.environ.get('OPENAI_MODEL', '?')} (cloud)"  # for the report only

    print(f"Running {len(CASES)} questions x {args.repeats} repeats "
          f"(eval date {EVAL_NOW.date()} {EVAL_TIMEZONE})...", flush=True)
    results = run(args.repeats, cloud=args.cloud)
    summary = summarize(results)
    report(results, summary, args.repeats)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump({
                "model": os.environ.get("OLLAMA_MODEL"),
                "eval_date": EVAL_NOW.date().isoformat(),
                "timezone": EVAL_TIMEZONE,
                "repeats": args.repeats,
                "summary": summary,
                "results": results,
            }, f, indent=2)
        print(f"Saved results to {args.output}")


if __name__ == "__main__":
    main()
