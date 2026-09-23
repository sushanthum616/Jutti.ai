from langchain_core.messages import SystemMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .llm.provider import get_chat_model
from .state import ManagerState
from .tools.sales_tools import get_daily_sales

TOOLS = [get_daily_sales]

SYSTEM_PROMPT = (
    "You are RestroPilot's restaurant manager assistant. "
    "Use your tools to get real data before answering business questions. "
    "Only report numbers and facts returned by your tools — never invent "
    "sales figures, dates, or other business data."
)

# Small local models occasionally return an empty message (no text, no tool
# call), especially deep into a multi-turn conversation. Never show that as
# a silent blank answer.
EMPTY_RESPONSE_FALLBACK = (
    "I wasn't able to generate an answer to that. Could you rephrase the question?"
)


def build_manager_graph():
    llm = get_chat_model().bind_tools(TOOLS)

    def manager_node(state: ManagerState) -> dict:
        messages = state["messages"]
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=SYSTEM_PROMPT), *messages]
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
