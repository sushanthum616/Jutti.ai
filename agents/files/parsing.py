"""Turn an uploaded CSV or Excel file into a plain table of text cells.

Everything here treats the file as untrusted: sizes are capped before parsing,
Excel formulas are never run (cached values only, read-only mode), and the cells
stay text until compute.py reads them as numbers. Text in a cell is data; it is
never shown to the model as an instruction.
"""

import csv
import io
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 50
MAX_CELL_CHARS = 200
MAX_NAME_CHARS = 120
# An .xlsx is a zip; refuse one that would expand far beyond its size (zip bomb).
MAX_XLSX_UNZIPPED_BYTES = 60 * 1024 * 1024
CSV_SUFFIXES = (".csv", ".txt")
XLSX_SUFFIXES = (".xlsx",)
ENCODINGS = ("utf-8-sig", "cp1252")
CURRENCY_SYMBOLS = ("$", "£", "€", "₹")


class FileProblem(ValueError):
    """The file can't be used; the message is safe to show the manager."""


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime) and value.time() == time(0):
        value = value.date()
    if isinstance(value, (date, datetime)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())[:MAX_CELL_CHARS]


def _excel_cell(cell) -> object:
    """A cell's saved value, with "$" kept when Excel shows it as money (the
    currency lives in the number format, not the value)."""
    value = cell.value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number_format = getattr(cell, "number_format", "") or ""
        symbol = next((s for s in CURRENCY_SYMBOLS if s in number_format), None)
        if symbol:
            amount = int(value) if float(value).is_integer() else round(value, 2)
            return f"-{symbol}{abs(amount)}" if amount < 0 else f"{symbol}{amount}"
    return value


def _column_names(header: list[str]) -> tuple[str, ...]:
    """Header cells as unique, non-empty names ("Column 3" for a blank one)."""
    names: list[str] = []
    for index, raw in enumerate(header, start=1):
        name = raw or f"Column {index}"
        base, n = name, 2
        while name.casefold() in (existing.casefold() for existing in names):
            name, n = f"{base} ({n})", n + 1
        names.append(name)
    return tuple(names)


def _table(name: str, raw_rows: list[list[object]]) -> Table:
    rows = [[_cell(v) for v in row] for row in raw_rows]
    rows = [row for row in rows if any(row)]
    if len(rows) < 2:
        raise FileProblem("The file needs a header row and at least one row of data.")
    width = max(len(row) for row in rows)
    if width > MAX_COLUMNS:
        raise FileProblem(f"The file has more than {MAX_COLUMNS} columns.")
    if len(rows) - 1 > MAX_ROWS:
        raise FileProblem(f"The file has more than {MAX_ROWS:,} rows.")
    padded = [row + [""] * (width - len(row)) for row in rows]
    return Table(
        name=name,
        columns=_column_names(padded[0]),
        rows=tuple(tuple(row) for row in padded[1:]),
    )


def _decode(data: bytes) -> str:
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FileProblem("The CSV file's text encoding couldn't be read. Save it as UTF-8 CSV.")


def _read_csv(name: str, data: bytes) -> Table:
    text = _decode(data)
    if "\x00" in text:
        raise FileProblem("That doesn't look like a CSV file.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows: list[list[object]] = []
    try:
        for row in csv.reader(io.StringIO(text), dialect):
            rows.append(row)
            if len(rows) > MAX_ROWS + 1:
                break
    except csv.Error:
        raise FileProblem("The CSV file is malformed.") from None
    return _table(name, rows)


def _read_xlsx(name: str, data: bytes) -> Table:
    # Imported here so the agent still starts if openpyxl is missing (CSV keeps working).
    from openpyxl import load_workbook

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_XLSX_UNZIPPED_BYTES:
                raise FileProblem("The Excel file is too large once unpacked.")
        # read_only streams rows; data_only reads saved values and never evaluates formulas.
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except FileProblem:
        raise
    except Exception:  # openpyxl raises many types for damaged or non-Excel files
        raise FileProblem("The Excel file couldn't be opened. Save it as .xlsx or CSV.") from None
    try:
        sheet = workbook.worksheets[0]
        rows: list[list[object]] = []
        for row in sheet.iter_rows():
            rows.append([_excel_cell(cell) for cell in row[:MAX_COLUMNS + 1]])
            if len(rows) > MAX_ROWS + 1:
                break
    finally:
        workbook.close()
    return _table(name, rows)


def safe_name(name: str) -> str:
    """The file's name without any folder part, trimmed for display."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return " ".join(base.split())[:MAX_NAME_CHARS] or "upload"


def read_table(name: str, data: bytes) -> Table:
    """A table from an uploaded file, or FileProblem with a message for the manager."""
    name = safe_name(name)
    if len(data) > MAX_FILE_BYTES:
        raise FileProblem(f"The file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    if not data:
        raise FileProblem("The file is empty.")
    lower = name.lower()
    if lower.endswith(XLSX_SUFFIXES):
        return _read_xlsx(name, data)
    if lower.endswith(CSV_SUFFIXES):
        return _read_csv(name, data)
    raise FileProblem("Only CSV and Excel (.xlsx) files can be read.")
