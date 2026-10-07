from datetime import datetime

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .llm.provider import get_chat_model
from .state import ManagerState
from .tools.inventory_tools import get_stock_levels
from .tools.periods import restaurant_today
from .tools.sales_tools import get_sales_for_dates, get_sales_for_period

TOOLS = [get_sales_for_period, get_sales_for_dates, get_stock_levels]

# Small local models occasionally return an empty message (no text, no tool
# call), especially deep into a multi-turn conversation. Never show that as
# a silent blank answer.
EMPTY_RESPONSE_FALLBACK = (
    "I wasn't able to generate an answer to that. Could you rephrase the question?"
)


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


def build_manager_graph():
    llm = get_chat_model().bind_tools(TOOLS)

    def manager_node(state: ManagerState) -> dict:
        messages = [SystemMessage(content=build_system_prompt()), *state["messages"]]
        response = llm.invoke(messages)
        if is_blank(response):
            response.content = EMPTY_RESPONSE_FALLBACK
        return {"messages": [response]}

    graph = StateGraph(ManagerState)
    graph.add_node("manager", manager_node)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.set_entry_point("manager")
    graph.add_conditional_edges("manager", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "manager")
    return graph.compile()
