"""Live progress for one agent run, as events the Assistant can show while it works.

Events, in order (each is one JSON object):
    run_started    the run has begun
    step_started   the model chose a tool; `label` says what is being checked and
                   `role` which specialist's toolkit it belongs to
    step_finished  that tool returned; `status` is done, unavailable or invalid_request
    answer         the final answer and evidence, same shape as POST /query
    error          the run failed; nothing after it

Step labels and roles are written here from the tool name and its arguments,
never by the model. The roles (orchestrator, inventory, analyst) are how the
Assistant presents one agent's toolkits: there is one model loop, and each tool
belongs to exactly one specialist role. The answer is sent once, after the manager's guards have checked it
(citations added, raw JSON or code replaced), so the page never shows text that
is later taken back.
"""

import json
from collections.abc import Iterator
from datetime import date
from typing import Protocol
from urllib.parse import urlsplit

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from .formatting import format_date_range
from .tools.compare_tools import LABELS as COMPARISON_LABELS
from .tools.review_tools import DEFAULT_DAYS as DEFAULT_REVIEW_DAYS

MAX_LABEL_TEXT = 40
GENERIC_LABEL = "Looking up restaurant data"
PERIOD_TEXT = {
    "today": "today",
    "yesterday": "yesterday",
    "this_week": "this week",
    "last_week": "last week",
    "last_7_days": "the last 7 days",
    "this_month": "this month",
    "last_month": "last month",
}


ROLES = ("orchestrator", "inventory", "analyst")
TOOL_ROLES = {
    # Analyst: why numbers moved and what comes next.
    "get_sales_for_period": "analyst",
    "get_sales_for_dates": "analyst",
    "compare_sales": "analyst",
    "get_top_dishes": "analyst",
    "get_demand_forecast": "analyst",
    "analyze_file": "analyst",
    # Inventory: stock, waste, shortages and supplier prices.
    "get_stock_levels": "inventory",
    "get_ingredient_waste": "inventory",
    "check_forecast_shortages": "inventory",
    "web_search": "inventory",
    "fetch_page": "inventory",
    # Orchestrator: plans the work, policies and guest feedback.
    "load_skill": "orchestrator",
    "search_restaurant_docs": "orchestrator",
    "get_reviews": "orchestrator",
}


def step_role(tool: str) -> str:
    """The specialist a tool belongs to; anything unlisted is the orchestrator's."""
    return TOOL_ROLES.get(tool, "orchestrator")


class StreamingGraph(Protocol):
    def stream(self, state: dict, config: dict | None = None, stream_mode: str | None = None) -> Iterator[dict]: ...


def _short(value: object) -> str:
    """Model-supplied text, trimmed so a label stays one line."""
    text = " ".join(str(value).split())
    return text if len(text) <= MAX_LABEL_TEXT else text[: MAX_LABEL_TEXT - 1] + "…"


def _dates(args: dict) -> str | None:
    try:
        first = date.fromisoformat(str(args.get("first_day")))
        last = date.fromisoformat(str(args.get("last_day")))
    except ValueError:
        return None
    return format_date_range(first, last) if first <= last else None


def step_label(tool: str, args: dict) -> str:
    """What the Assistant shows while a tool runs, e.g. "Checking sales for last month"."""
    if tool == "get_sales_for_period":
        period = PERIOD_TEXT.get(str(args.get("period")))
        return f"Checking sales for {period}" if period else "Checking sales"
    if tool == "get_sales_for_dates":
        return f"Checking sales for {_dates(args) or 'the requested dates'}"
    if tool == "get_stock_levels":
        ingredient = (args.get("ingredient") or "").strip()
        return f"Checking {_short(ingredient)} stock" if ingredient else "Checking all stock levels"
    if tool == "get_ingredient_waste":
        ingredient = _short(args.get("ingredient") or "ingredient")
        dates = _dates(args)
        return f"Checking {ingredient} waste" + (f" for {dates}" if dates else "")
    if tool == "search_restaurant_docs":
        return "Searching policy documents"
    if tool == "load_skill":
        return f"Loading the {_short(args.get('name') or 'requested')} skill"
    if tool == "get_reviews":
        return _reviews_label(args)
    if tool == "get_demand_forecast":
        return "Checking the demand forecast"
    if tool == "check_forecast_shortages":
        return "Checking the forecast for shortages"
    if tool == "compare_sales":
        labels = COMPARISON_LABELS.get(str(args.get("period")))
        return f"Comparing sales: {labels[0]} vs {labels[1]}" if labels else "Comparing sales"
    if tool == "web_search":
        query = (args.get("query") or "").strip()
        return f'Searching the web for "{_short(query)}"' if query else "Searching the web"
    if tool == "fetch_page":
        return _page_label(args.get("url"))
    if tool == "analyze_file":
        return "Calculating from the attached file"
    return GENERIC_LABEL


def _page_label(url: object) -> str:
    try:
        host = urlsplit(str(url or "")).hostname
    except ValueError:
        host = None
    return f"Reading {_short(host)}" if host else "Reading a web page"


def _reviews_label(args: dict) -> str:
    days = args.get("days") or DEFAULT_REVIEW_DAYS
    max_rating = args.get("max_rating")
    which = f"{max_rating}-star-or-lower reviews" if max_rating else "reviews"
    when = "today" if days == 1 else f"the last {days} days"
    return f"Reading {which} from {when}"


def step_status(message: ToolMessage) -> str:
    """done, or the tool's own error code (data_unavailable is shown as unavailable)."""
    try:
        result = json.loads(message.content)
    except (TypeError, ValueError):
        return "done"
    error = result.get("error") if isinstance(result, dict) else None
    if error == "data_unavailable":
        return "unavailable"
    return str(error) if error else "done"


def message_events(run_id: str, message: BaseMessage) -> list[dict]:
    """step_started for each tool the model chose, or step_finished for a tool result."""
    if isinstance(message, AIMessage):
        return [
            {
                "type": "step_started",
                "run_id": run_id,
                "step_id": call["id"],
                "tool": call["name"],
                "label": step_label(call["name"], call.get("args") or {}),
                "role": step_role(call["name"]),
            }
            for call in message.tool_calls
        ]
    if isinstance(message, ToolMessage):
        return [
            {
                "type": "step_finished",
                "run_id": run_id,
                "step_id": message.tool_call_id,
                "tool": message.name,
                "status": step_status(message),
            }
        ]
    return []


def run_steps(
    graph: StreamingGraph, question: str, run_id: str, config: dict, transcript: list[BaseMessage],
    extra_state: dict | None = None,
) -> Iterator[dict]:
    """Step events as each graph node finishes; every message is also added to `transcript`.
    `extra_state` adds graph state other than messages, such as the attached file."""
    transcript.append(HumanMessage(content=question))
    state = {"messages": list(transcript), **(extra_state or {})}
    updates = graph.stream(state, config=config, stream_mode="updates")
    for update in updates:
        for node_output in update.values():
            for message in (node_output or {}).get("messages", []):
                transcript.append(message)
                yield from message_events(run_id, message)
