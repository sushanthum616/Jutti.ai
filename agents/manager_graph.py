import json
import logging
import re
from datetime import datetime
from decimal import Decimal

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from pydantic import ValidationError

from .about import about_reply, is_about_question
from .llm.failover import ModelFailover
from .llm.provider import get_chat_model, get_fallback_chat_model
from .schemas.docs import PolicySearch
from .skills import shipped_skills, skill_index, skills_enabled
from .restaurant_profile import configured_restaurant_name
from .state import ManagerState
from .tools.backend import invalid_request
from .tools.compare_tools import compare_sales
from .tools.dish_tools import get_top_dishes
from .tools.demand_tools import get_demand_forecast
from .files.store import FILES
from .tools.docs_tools import search_restaurant_docs
from .tools.file_tools import FILE_STATE_KEY, analyze_file, file_prompt
from .tools.inventory_tools import get_stock_levels
from .tools.periods import restaurant_today
from .tools.readiness_tools import check_forecast_shortages
from .tools.review_tools import get_reviews
from .tools.sales_tools import get_sales_for_dates, get_sales_for_period
from .tools.skill_tools import load_skill
from .tools.waste_tools import get_ingredient_waste
from .tools.web_safety import (
    links_in_text,
    normalize_url,
    page_limit_problem,
    result_urls,
    search_limit_problem,
)
from .tools.web_tools import fetch_page, web_search

logger = logging.getLogger(__name__)

# Always visible to the model.
BASE_TOOLS = [
    get_sales_for_period,
    get_sales_for_dates,
    compare_sales,
    get_top_dishes,
    get_stock_levels,
    get_ingredient_waste,
    check_forecast_shortages,
    get_demand_forecast,
    search_restaurant_docs,
    load_skill,
]
# Visible only after a skill that lists them is loaded (SKILL.md "tools:" line).
SKILL_ONLY_TOOLS = [get_reviews, web_search, fetch_page]
# Visible only while the manager has a spreadsheet attached to the chat.
FILE_TOOLS = [analyze_file]
# Everything the tool node can run.
TOOLS = [*BASE_TOOLS, *SKILL_ONLY_TOOLS, *FILE_TOOLS]
SKILL_TOOL = load_skill.name
_TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}
_unknown = {name for skill in shipped_skills().values() for name in skill.tools} - set(_TOOLS_BY_NAME)
if _unknown:
    raise ValueError(f"Skills list tools that do not exist: {sorted(_unknown)}")
DOCS_TOOL = search_restaurant_docs.name
# Tools whose answers rest on the research demand forecast; their limits are appended.
FORECAST_TOOLS = frozenset({check_forecast_shortages.name, get_demand_forecast.name})
WEB_SEARCH_TOOL = web_search.name
WEB_PAGE_TOOL = fetch_page.name
# The web sources line lists at most this many links: pages read first, then search results.
MAX_WEB_SOURCES = 5

# Small local models occasionally return an empty message (no text, no tool
# call), especially deep into a multi-turn conversation. Never show that as
# a silent blank answer.
EMPTY_RESPONSE_FALLBACK = (
    "I wasn't able to generate an answer to that. Could you rephrase the question?"
)

# Tool error codes are for the model. A small model sometimes replies with just
# the code ("data_unavailable"); the manager should see the explanation instead.
TOOL_ERROR_CODES = frozenset({"data_unavailable", "invalid_request"})
GENERIC_ERROR_EXPLANATION = "The data needed to answer that is unavailable right now."

# The assistant is a restaurant tool, not a general coding chatbot. Small models
# write code on request anyway, so out-of-scope code replies are replaced here.
OUT_OF_SCOPE_CODE_REPLY = (
    "I'm RestroPilot's restaurant assistant, so I don't write code. I can help with "
    "completed sales, top dishes, ingredient stock, forecast shortages and recorded waste for your restaurant."
)
# Input guard: "write/create/generate ... code/program/script/function/query".
# Checked before the model runs, so the answer is instant and always the same.
CODE_REQUEST = re.compile(
    r"\b(write|create|generate|build|make)\b.*\b(code|program|script|function|class|"
    r"query|python|javascript|java|sql)\b",
    re.IGNORECASE,
)
# Output guard (second layer): a fenced block of anything except JSON (raw JSON is handled by replace_json_reply).
CODE_FENCE = re.compile(r"```(?!json\b)[\w+-]*\n")


def build_system_prompt(
    now: datetime | None = None, timezone: str | None = None, restaurant_name: str | None = None
) -> str:
    """Rebuilt on every turn so the date is always current. The model has no
    clock of its own; without this it can't place "today" or "last week"."""
    today = restaurant_today(now, timezone)
    return (
        "You are RestroPilot's restaurant manager assistant.\n"
        f"Today is {today:%A}, {today.isoformat()}, in the restaurant's local timezone.\n"
        "Use your tools to get real data before answering business questions. "
        "For relative time ranges (today, yesterday, this week, last week, the last "
        "7 days, this month, last month), use get_sales_for_period instead of "
        "calculating dates. Use get_sales_for_dates only for specific calendar "
        "dates; both days are included.\n"
        "Only report numbers returned by your tools. Never invent sales figures, "
        "dates, or other business data.\n"
        f"{_one_restaurant_rule(restaurant_name)}"
        "If a tool returns invalid_request, your arguments were wrong: fix them and "
        "call the tool again. Never ask the user about tool arguments. If a tool "
        "returns data_unavailable, tell the user the data is unavailable and why; "
        "do not guess.\n"
        "For which dishes or menu items sold the most, use get_top_dishes.\n"
        "For what will run short, whether stock covers the coming days or Saturday, "
        "or what to order, use check_forecast_shortages. For how busy the coming days "
        "will be, use get_demand_forecast.\n"
        "Sales revenue means the recorded subtotal of completed orders. It is not "
        "profit, and it excludes taxes, tips, and refunds.\n"
        "Reply in English unless the manager writes in another language; then reply "
        "in the same language as the manager's question. Always write tool arguments in English.\n"
        f"{_skills_section()}"
    )


def _one_restaurant_rule(name: str | None) -> str:
    """Your tools only read one restaurant; say so when asked about another."""
    this = name or "this one restaurant"
    return (
        f"All your data is for {this} only. If the manager asks about a different "
        f"restaurant or location, say you only have data for {this}, and never "
        "present its numbers as another restaurant's.\n"
    )


def _skills_section() -> str:
    """The skill index, or nothing when AGENT_SKILLS=off.

    Only the prompt changes; the tool list stays the same. On qwen2.5:3b this index
    sent policy questions to load_skill (2/15 reached search_restaurant_docs, 15/15
    without it), while removing the load_skill tool made some tool calls come back
    empty (chickpea waste 0/10). See agents/evals/results/2026-11-25-*.
    """
    if not skills_enabled():
        return ""
    return (
        "Skills: when a request matches one of these, call load_skill with its name "
        "first, then follow its steps.\n"
        f"{skill_index(shipped_skills())}"
    )


ANSWER_NOW = (
    "Write your answer to the manager now, in plain text, using only the tool results above. "
    "Do not call any tools."
)


def _has_tool_results(history: list[BaseMessage]) -> bool:
    return any(isinstance(message, ToolMessage) for message in _this_turn(history))


def is_blank(response: AIMessage) -> bool:
    text = response.content if isinstance(response.content, str) else str(response.content)
    return not text.strip() and not response.tool_calls


def _tool_error_detail(message: ToolMessage, code: str) -> str | None:
    try:
        result = json.loads(message.content)
    except (TypeError, ValueError):
        return None
    if isinstance(result, dict) and result.get("error") == code:
        detail = result.get("detail")
        return detail if isinstance(detail, str) and detail.strip() else None
    return None


def explain_bare_error_code(response: AIMessage, history: list[BaseMessage]) -> str | None:
    """The tool's own explanation when the model's whole reply is an error code, else None.

    Deterministic on purpose: rewording the prompt to fix this would risk
    destabilizing a small model's tool calling (see the routing eval history).
    """
    if response.tool_calls or not isinstance(response.content, str):
        return None
    code = response.content.strip().strip("`'\".").lower()
    if code not in TOOL_ERROR_CODES:
        return None
    for message in reversed(history):
        if isinstance(message, ToolMessage):
            detail = _tool_error_detail(message, code)
            if detail:
                return detail
    return GENERIC_ERROR_EXPLANATION


def _tool_summary(message: ToolMessage) -> str | None:
    try:
        result = json.loads(message.content)
    except (TypeError, ValueError):
        return None
    summary = result.get("summary") if isinstance(result, dict) else None
    return summary if isinstance(summary, str) and summary.strip() else None


def replace_json_reply(response: AIMessage, history: list[BaseMessage]) -> str | None:
    """The latest tool summary when the model answered with raw JSON, else None.

    A small model sometimes echoes a tool's data as JSON instead of writing a
    sentence. The numbers are right but unreadable for a manager.
    """
    if response.tool_calls or not isinstance(response.content, str):
        return None
    text = response.content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    if not text.startswith(("[", "{")):
        return None
    try:
        json.loads(text)
    except ValueError:
        return None
    for message in reversed(history):
        if isinstance(message, ToolMessage) and (summary := _tool_summary(message)):
            return summary
    return None


def is_code_request(question: str) -> bool:
    return bool(CODE_REQUEST.search(question))


def _latest_question(history: list[BaseMessage]) -> str | None:
    """The user's question when it is the newest message (the first manager pass)."""
    if history and isinstance(history[-1], HumanMessage) and isinstance(history[-1].content, str):
        return history[-1].content
    return None


def refuse_code_reply(response: AIMessage) -> str | None:
    """The scope message when the model answered with a code block, else None.

    Deterministic for the same reason as the other backstops: adding scope rules
    to the prompt destabilized the small model's tool calling.
    """
    if response.tool_calls or not isinstance(response.content, str):
        return None
    return OUT_OF_SCOPE_CODE_REPLY if CODE_FENCE.search(response.content) else None


def _this_turn(history: list[BaseMessage]) -> list[BaseMessage]:
    """Messages after the user's latest question."""
    for position in range(len(history) - 1, -1, -1):
        if isinstance(history[position], HumanMessage):
            return history[position + 1:]
    return history


def _policy_citations(message: ToolMessage) -> list[str]:
    try:
        result = PolicySearch.model_validate_json(message.content)
    except (ValidationError, ValueError, TypeError):
        return []
    return [passage.citation for passage in result.passages]


def cite_policy_sources(response: AIMessage, history: list[BaseMessage]) -> str | None:
    """The answer with a "Sources:" line when this turn retrieved policy passages, else None.

    Appended in code from the tool's results, like evidence cards: the model
    can neither invent a citation nor leave one out.
    """
    if response.tool_calls or not isinstance(response.content, str):
        return None
    if response.content.strip() == EMPTY_RESPONSE_FALLBACK:
        return None  # no answer was produced, so nothing was based on these sources
    citations: list[str] = []
    for message in _this_turn(history):
        if isinstance(message, ToolMessage) and message.name == DOCS_TOOL:
            citations += [c for c in _policy_citations(message) if c not in citations]
    if not citations:
        return None
    return f"{response.content.rstrip()}\n\nSources: {'; '.join(citations)}"


def _page_url(message: ToolMessage) -> str | None:
    """The link of a successful fetch_page result."""
    try:
        result = json.loads(message.content)
    except (TypeError, ValueError):
        return None
    if not isinstance(result, dict) or "error" in result or not isinstance(result.get("url"), str):
        return None
    return result["url"]


def _unique_links(links: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for link in links:
        seen.setdefault(normalize_url(link), link)
    return list(seen.values())


def cite_web_sources(response: AIMessage, history: list[BaseMessage]) -> str | None:
    """The answer with a "Web sources" line when this turn used the web tools, else None.

    Appended in code, like policy sources, so a web-based answer always shows where
    it came from and that those pages are not verified by the restaurant. Sources are
    the pages read plus web links the answer itself gives; the search results are
    listed only when the answer used neither. A link the tools never returned is
    never cited.
    """
    if response.tool_calls or not isinstance(response.content, str):
        return None
    if response.content.strip() == EMPTY_RESPONSE_FALLBACK:
        return None
    turn = [m for m in _this_turn(history) if isinstance(m, ToolMessage)]
    pages = [url for m in turn if m.name == WEB_PAGE_TOOL and (url := _page_url(m))]
    found = [url for m in turn if m.name == WEB_SEARCH_TOOL for url in result_urls(m)]
    known = {normalize_url(url): url for url in reversed([*pages, *found])}
    mentioned = [known[key] for key in map(normalize_url, links_in_text(response.content)) if key in known]
    sources = (_unique_links([*pages, *mentioned]) or _unique_links(found))[:MAX_WEB_SOURCES]
    if not sources:
        return None
    return f"{response.content.rstrip()}\n\nWeb sources (public pages, not verified): {'; '.join(sources)}"


# "$1.85", "$1,234.50/kg", "$1–3/kg": one stated price, with an optional range and unit.
STATED_PRICE = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?(?:\s?[–-]\s?\$?\d[\d,]*(?:\.\d{1,2})?)?(?:\s?/\s?[A-Za-z]{1,12})?")
NUMBER_IN_PRICE = re.compile(r"\d[\d,]*(?:\.\d{1,2})?")
UNVERIFIED_PRICE = "(price not confirmed on the pages read)"
WEB_TOOLS = frozenset({WEB_SEARCH_TOOL, WEB_PAGE_TOOL})


def _amounts(text: str) -> set[Decimal]:
    return {Decimal(n.replace(",", "")) for n in NUMBER_IN_PRICE.findall(text)}


def remove_unverified_prices(response: AIMessage, history: list[BaseMessage]) -> str | None:
    """The answer with every dollar amount the tools never returned replaced, or None.

    Only for answers that used the web tools: the 9B, asked to answer from pages it had
    read, sometimes added a price from memory ("$1.85/kg" for a supplier it never read,
    in 3 of 3 runs once). Every number in a stated price must appear as a price in this
    question's tool results, or the price is replaced with a note.
    """
    if response.tool_calls or not isinstance(response.content, str):
        return None
    turn = [m for m in _this_turn(history) if isinstance(m, ToolMessage)]
    if not any(m.name in WEB_TOOLS for m in turn):
        return None
    # Amounts the tools showed as prices ("$1.85"), not any number: the skill's own step
    # numbers ("1.", "3.") or a pack size must not vouch for a price.
    known = {amount for m in turn if m.name != SKILL_TOOL
             for price in STATED_PRICE.findall(str(m.content)) for amount in _amounts(price)}
    changed = False

    def check(match: re.Match) -> str:
        nonlocal changed
        if _amounts(match.group(0)) <= known:
            return match.group(0)
        changed = True
        return UNVERIFIED_PRICE

    text = STATED_PRICE.sub(check, response.content)
    return text if changed else None


def note_forecast_limits(response: AIMessage, history: list[BaseMessage]) -> str | None:
    """The answer with the forecast's limits appended when this turn used the demand
    forecast, else None. Appended in code like policy sources, so a small model can't
    present a research forecast as certain by leaving the caveat out."""
    if response.tool_calls or not isinstance(response.content, str):
        return None
    if response.content.strip() == EMPTY_RESPONSE_FALLBACK:
        return None
    for message in reversed(_this_turn(history)):
        if isinstance(message, ToolMessage) and message.name in FORECAST_TOOLS:
            try:
                limits = json.loads(message.content).get("limits")
            except (TypeError, ValueError, AttributeError):
                return None
            return f"{response.content.rstrip()}\n\nNote: {limits}" if limits else None
    return None


def _loaded_skills(history: list[BaseMessage]) -> set[str]:
    """Skills successfully loaded since the user's latest question."""
    loaded = set()
    for message in _this_turn(history):
        if isinstance(message, ToolMessage) and message.name == SKILL_TOOL:
            try:
                result = json.loads(message.content)
            except (TypeError, ValueError):
                continue
            if isinstance(result, dict) and "error" not in result and result.get("skill"):
                loaded.add(result["skill"])
    return loaded


def active_tools(history: list[BaseMessage], has_file: bool = False) -> list:
    """The tools the model may use next: the base tools, plus the tools of any
    skill loaded for the current question (unlocks last for one question only),
    plus the file tool while a spreadsheet is attached."""
    skills = shipped_skills()
    unlocked = {name for skill in _loaded_skills(history) if skill in skills for name in skills[skill].tools}
    return [*BASE_TOOLS, *(tool for tool in SKILL_ONLY_TOOLS if tool.name in unlocked),
            *(FILE_TOOLS if has_file else [])]


def wants_cloud(history: list[BaseMessage]) -> bool:
    """Whether a skill loaded for the current question is marked `model: cloud`."""
    skills = shipped_skills()
    return any(skills[name].model == "cloud" for name in _loaded_skills(history) if name in skills)


# One tool at most this many times for one question. Live QA 2026-12-03: "How much
# did we waste this month?" called the waste tool 28 times in one step (93.5 s, past
# the page's 90 s limit), or ingredient by ingredient until the step limit. Eight
# still fits a week of daily sales (7 calls).
MAX_CALLS_PER_TOOL = 8


CAP_REFUSAL = "times at once. Answer from the results you have"


def _cap_reached(history: list[BaseMessage]) -> bool:
    """Whether a call was refused by MAX_CALLS_PER_TOOL for the current question."""
    for message in reversed(history):
        if isinstance(message, HumanMessage):
            return False
        if isinstance(message, ToolMessage) and CAP_REFUSAL in str(message.content):
            return True
    return False


def _calls_this_question(history: list[BaseMessage]) -> dict[str, int]:
    """How many times each tool has already run (or been refused) for the current question."""
    counts: dict[str, int] = {}
    for message in reversed(history):
        if isinstance(message, HumanMessage):
            break
        if isinstance(message, ToolMessage) and message.name:
            counts[message.name] = counts.get(message.name, 0) + 1
    return counts


def split_tool_calls(message: AIMessage, history: list[BaseMessage],
                     has_file: bool = False) -> tuple[list[dict], list[ToolMessage]]:
    """The calls the model may make now, and refusals for the rest.

    active_tools() decides what the model is shown; this enforces it when the
    tools run, so a skill-only tool (the web, reviews) never runs unless its skill
    was loaded for this question, even if the model names it from memory or
    because a web page told it to. It also caps fetch_page at
    MAX_PAGES_PER_QUESTION, web_search at MAX_SEARCHES_PER_QUESTION, and any one
    tool at MAX_CALLS_PER_TOOL per question; parallel calls arrive together here, so
    they are counted in order.
    """
    available = {tool.name for tool in active_tools(history, has_file)}
    permitted, refused = [], []
    counts = _calls_this_question(history)
    for call in message.tool_calls:
        counts[call["name"]] = counts.get(call["name"], 0) + 1
        if call["name"] not in available:
            detail = (f"{call['name']} is not available for this question. If a skill lists it, "
                      "call load_skill with that skill first.")
        elif call["name"] == WEB_PAGE_TOOL and (problem := page_limit_problem(history, call["id"])):
            detail = f"{problem}."
        elif call["name"] == WEB_SEARCH_TOOL and (problem := search_limit_problem(history, call["id"])):
            detail = f"{problem}."
        elif counts[call["name"]] > MAX_CALLS_PER_TOOL:
            detail = (f"{call['name']} runs at most {MAX_CALLS_PER_TOOL} {CAP_REFUSAL}, say they are "
                      "incomplete, and ask which items the manager wants.")
        else:
            permitted.append(call)
            continue
        refused.append(ToolMessage(content=json.dumps(invalid_request(detail)), name=call["name"],
                                   tool_call_id=call["id"]))
    return permitted, refused


def build_manager_graph():
    # The local model answers; the cloud one only when the local one can't be
    # reached and CLOUD_FALLBACK=on (agents/llm/failover.py).
    model = ModelFailover(get_chat_model(), get_fallback_chat_model())

    def manager_node(state: ManagerState) -> dict:
        question = _latest_question(state["messages"])
        if question and is_code_request(question):
            return {"messages": [AIMessage(content=OUT_OF_SCOPE_CODE_REPLY)]}
        if question and is_about_question(question):
            return {"messages": [AIMessage(content=about_reply())]}
        attached = FILES.get(state.get(FILE_STATE_KEY))
        prompt = build_system_prompt(restaurant_name=configured_restaurant_name()) + (file_prompt(attached) if attached else "")
        messages = [SystemMessage(content=prompt), *state["messages"]]
        if _cap_reached(state["messages"]):
            # The model kept asking for the same tool; with tools off it must answer now.
            response = model.invoke([*messages, HumanMessage(content=ANSWER_NOW)], [],
                                    prefer_cloud=wants_cloud(state["messages"]))
        else:
            response = model.invoke(messages, active_tools(state["messages"], attached is not None),
                                     prefer_cloud=wants_cloud(state["messages"]))
        if is_blank(response) and _has_tool_results(state["messages"]):
            logger.info("Blank reply after tool results; asking once more with tools off")
            # Ollama drops a tool call it can't parse and returns nothing (seen on the 9B
            # after reading web pages: 225 tokens generated, empty reply). With tools off,
            # the model can only write its answer from the results it already has.
            response = model.invoke([*messages, HumanMessage(content=ANSWER_NOW)], [],
                                    prefer_cloud=wants_cloud(state["messages"]))
        if is_blank(response):
            response.content = EMPTY_RESPONSE_FALLBACK
        replacement = (
            explain_bare_error_code(response, state["messages"])
            or replace_json_reply(response, state["messages"])
            or refuse_code_reply(response)
        )
        if replacement:
            response.content = replacement
        cited = cite_policy_sources(response, state["messages"])
        if cited:
            response.content = cited
        noted = note_forecast_limits(response, state["messages"])
        if noted:
            response.content = noted
        checked = remove_unverified_prices(response, state["messages"])
        if checked:
            response.content = checked
        web_cited = cite_web_sources(response, state["messages"])
        if web_cited:
            response.content = web_cited
        return {"messages": [response]}

    graph = StateGraph(ManagerState)
    graph.add_node("manager", manager_node)
    tool_node = ToolNode(TOOLS)

    def tools_node(state: ManagerState, config: RunnableConfig) -> dict:
        messages = state["messages"]
        has_file = FILES.get(state.get(FILE_STATE_KEY)) is not None
        permitted, refused = split_tool_calls(messages[-1], messages, has_file)
        ran: list[BaseMessage] = []
        if permitted:
            allowed_call = messages[-1].model_copy(update={"tool_calls": permitted})
            ran = tool_node.invoke({**state, "messages": [*messages[:-1], allowed_call]}, config)["messages"]
        return {"messages": [*ran, *refused]}

    graph.add_node("tools", tools_node)
    graph.set_entry_point("manager")
    graph.add_conditional_edges("manager", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "manager")
    return graph.compile()
