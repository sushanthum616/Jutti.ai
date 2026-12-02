"""What the file tool returns (agents/files/compute.py), strict so evidence can recognise it."""

from pydantic import BaseModel, ConfigDict


class GroupValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group: str
    value: str


class FileCalculation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    calculation: str
    filter: str | None
    rows_used: int
    value: str | None
    skipped_cells: int
    groups: list[GroupValue]
    group_by: str | None = None
    group_count: int | None = None
    summary: str


class UploadedFile(BaseModel):
    """The upload route's reply: what the page shows in the attachment chip."""

    model_config = ConfigDict(extra="forbid")

    file_id: str
    name: str
    rows: int
    columns: list[str]
