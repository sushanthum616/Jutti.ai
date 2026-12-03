"""Uploaded tables, kept in memory for a short time.

The agent keeps no database of its own, so an upload lives only in this
process: it is gone after FILE_TTL_SECONDS or a restart, and the page asks the
manager to attach it again. Nothing is written to disk or sent to the backend.
"""

import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass

from .compute import Column, describe_columns
from .parsing import Table

FILE_TTL_SECONDS = 2 * 60 * 60
MAX_FILES = 20


@dataclass(frozen=True)
class StoredFile:
    file_id: str
    table: Table
    columns: tuple[Column, ...]
    stored_at: float


class FileStore:
    def __init__(self, ttl_seconds: float = FILE_TTL_SECONDS, max_files: int = MAX_FILES,
                 clock=time.monotonic) -> None:
        self._ttl = ttl_seconds
        self._max = max_files
        self._clock = clock
        self._files: OrderedDict[str, StoredFile] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, table: Table) -> StoredFile:
        stored = StoredFile(str(uuid.uuid4()), table, describe_columns(table), self._clock())
        with self._lock:
            self._drop_expired()
            self._files[stored.file_id] = stored
            while len(self._files) > self._max:
                self._files.popitem(last=False)  # oldest first
        return stored

    def get(self, file_id: str | None) -> StoredFile | None:
        if not file_id:
            return None
        with self._lock:
            self._drop_expired()
            return self._files.get(file_id)

    def _drop_expired(self) -> None:
        now = self._clock()
        for key in [k for k, f in self._files.items() if now - f.stored_at > self._ttl]:
            del self._files[key]


# One store per agent process, shared by the upload route and the file tool.
FILES = FileStore()
