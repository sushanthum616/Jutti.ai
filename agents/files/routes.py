"""POST /api/v1/agent/files: a CSV or Excel file -> an id the chat sends with its questions.

The page sends the file as base64 JSON, like invoice photos, so the API stays
JSON-only. The table is parsed and kept in memory (store.py); the reply says
what was read so the page can show it in the attachment chip.
"""

import base64
import binascii
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..schemas.files import UploadedFile
from .parsing import MAX_FILE_BYTES, FileProblem, read_table
from .store import FILES

logger = logging.getLogger(__name__)

UPLOAD_PATH = "/api/v1/agent/files"
# base64 is 4 characters per 3 bytes, plus padding.
MAX_BASE64_CHARS = (MAX_FILE_BYTES + 2) // 3 * 4

router = APIRouter()


class FileUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=MAX_BASE64_CHARS)


@router.post(UPLOAD_PATH, response_model=UploadedFile)
def upload_file(body: FileUpload) -> UploadedFile:
    try:
        data = base64.b64decode(body.content, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="The file isn't valid base64.") from None
    try:
        table = read_table(body.name, data)
    except FileProblem as problem:
        raise HTTPException(status_code=422, detail=str(problem)) from None
    stored = FILES.add(table)
    # Size only: names and contents can be private business data.
    logger.info("File %s stored: %d rows, %d columns", stored.file_id, len(table.rows), len(table.columns))
    return UploadedFile(file_id=stored.file_id, name=table.name, rows=len(table.rows), columns=list(table.columns))
