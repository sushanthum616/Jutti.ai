import json
import re
from datetime import datetime

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from pydantic import ValidationError

from .llm.provider import get_chat_model
from .schemas.docs import PolicySearch
from .state import ManagerState
from .tools.docs_tools import search_restaurant_docs
from .tools.inventory_tools import get_stock_levels
from .tools.periods import restaurant_today
from .tools.sales_tools import get_sales_for_dates, get_sales_for_period
from .tools.waste_tools import get_ingredient_waste

TOOLS = [get_sales_for_period, get_sales_for_dates, get_stock_levels, get_ingredient_waste, search_restaurant_docs]
DOCS_TOOL = search_restaurant_docs.name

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
    "completed sales, ingredient stock and recorded waste for your restaurant."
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


def build_system_prompt(now: datetime | None = None, timezone: str | None = None) -> str:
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
        "If a tool returns invalid_request, your arguments were wrong: fix them and "
        "call the tool again. Never ask the user about tool arguments. If a tool "
        "returns data_unavailable, tell the user the data is unavailable and why; "
        "do not guess.\n"
        "Sales revenue means the recorded subtotal of completed orders. It is not "
        "profit, and it excludes taxes, tips, and refunds."
    )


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
    citations: list[str] = []
    for message in _this_turn(history):
        if isinstance(message, ToolMessage) and message.name == DOCS_TOOL:
            citations += [c for c in _policy_citations(message) if c not in citations]
    if not citations:
        return None
    return f"{response.content.rstrip()}\n\nSources: {'; '.join(citations)}"


def build_manager_graph():
    llm = get_chat_model().bind_tools(TOOLS)

    def manager_node(state: ManagerState) -> dict:
        question = _latest_question(state["messages"])
        if question and is_code_request(question):
            return {"messages": [AIMessage(content=OUT_OF_SCOPE_CODE_REPLY)]}
        messages = [SystemMessage(content=build_system_prompt()), *state["messages"]]
        response = llm.invoke(messages)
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
        return {"messages": [response]}

    graph = StateGraph(ManagerState)
    graph.add_node("manager", manager_node)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.set_entry_point("manager")
    graph.add_conditional_edges("manager", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "manager")
    return graph.compile()
