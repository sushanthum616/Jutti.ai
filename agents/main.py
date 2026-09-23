from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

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

        state["messages"].append(HumanMessage(content=question))
        state = graph.invoke(state)
        state["messages"][-1].pretty_print()


if __name__ == "__main__":
    main()
