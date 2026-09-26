from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, ToolMessage

load_dotenv()

from .manager_graph import build_manager_graph  # noqa: E402  (after load_dotenv)


def main() -> None:
    graph = build_manager_graph()
    state = {"messages": []}

    print("RestroPilot manager agent — type a question, or 'exit' to quit.\n")
    while True:
        try:
            question = input("you> ").strip()
        except EOFError:
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit"}:
            break

        turn_start = len(state["messages"])
        state["messages"].append(HumanMessage(content=question))
        state = graph.invoke(state)
        for message in state["messages"][turn_start:]:
            if isinstance(message, ToolMessage):
                print(f"  [tool {message.name}] {message.content}")
        state["messages"][-1].pretty_print()


if __name__ == "__main__":
    main()
