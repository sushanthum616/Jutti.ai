from typing import Annotated, TypedDict

from typing_extensions import NotRequired

from langgraph.graph.message import add_messages


class ManagerState(TypedDict):
    messages: Annotated[list, add_messages]
    # The chat's uploaded spreadsheet (agents/files/store.py), if one is attached.
    attached_file: NotRequired[str | None]
