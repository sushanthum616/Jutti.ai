import os
from datetime import datetime
from zoneinfo import ZoneInfo

from langchain_core.messages import SystemMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .llm.provider import get_chat_model
from .state import ManagerState
from .tools.sales_tools import get_sales_summary

TOOLS = [get_sales_summary]

# Small local models occasionally return an empty message (no text, no tool
# call), especially deep into a multi-turn conversation. Never show that as
# a silent blank answer.
EMPTY_RESPONSE_FALLBACK = (
    "I wasn't able to generate an answer to that. Could you rephrase the question?"
)


def build_system_prompt(now: datetime | None = None, timezone: str | None = None) -> str:
    """Rebuilt on every turn so the date is always current. The model has no
    clock of its own; without this it can't resolve "today" or "last week"."""
    tz = ZoneInfo(timezone or os.environ.get("RESTROPILOT_TIMEZONE", "America/Los_Angeles"))
    today = (now or datetime.now(tz)).astimezone(tz).date()
    return (
        "You are RestroPilot's restaurant manager assistant.\n"
        f"Today is {today:%A}, {today.isoformat()}, in the restaurant's local timezone.\n"
        "Use your tools to get real data before answering business questions. "
        "Convert relative dates like 'today', 'yesterday', or 'last week' into "
        "YYYY-MM-DD dates yourself before calling a tool.\n"
        "Only report numbers returned by your tools. Never invent sales figures, "
        "dates, or other business data. If a tool returns an error, tell the user "
        "the data is unavailable and why; do not guess.\n"
        "Sales revenue means the recorded subtotal of completed orders. It is not "
        "profit, and it excludes taxes, tips, and refunds."
    )


def build_manager_graph():
    llm = get_chat_model().bind_tools(TOOLS)

    def manager_node(state: ManagerState) -> dict:
        messages = [SystemMessage(content=build_system_prompt()), *state["messages"]]
        response = llm.invoke(messages)
        if not response.content and not response.tool_calls:
            response.content = EMPTY_RESPONSE_FALLBACK
        return {"messages": [response]}

    graph = StateGraph(ManagerState)
    graph.add_node("manager", manager_node)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.set_entry_point("manager")
    graph.add_conditional_edges("manager", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "manager")
    return graph.compile()
