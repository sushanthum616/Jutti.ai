"""Calculations on an uploaded table. The model picks the calculation; this code does it.

Same rule as the restaurant tools: the model never adds up numbers itself. It
names an operation, a column, and optionally a grouping and a filter, and gets
back exact figures with a one-line summary it can copy. Cells that aren't
numbers are skipped and counted, never guessed.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum

from .parsing import Table

DEFAULT_TOP = 5
MAX_TOP = 10
# A column is a number (or date) column when this share of its filled cells parse as one.
KIND_THRESHOLD = 0.8
MAX_LABEL_CHARS = 60
CURRENCY = re.compile(r"^(?:\$|£|€|₹|rs\.?|usd)\s*|\s*(?:usd)$", re.IGNORECASE)
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%b %d, %Y", "%B %d, %Y")
MONTHS = {name: index for index, name in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], start=1)}
YEAR_MONTH = re.compile(r"^(\d{4})-(\d{1,2})$")
CENT = Decimal("0.01")


class Operation(str, Enum):
    total = "total"
    average = "average"
    minimum = "min"
    maximum = "max"
    count = "count"
    count_distinct = "count_distinct"


NUMERIC_OPERATIONS = frozenset({Operation.total, Operation.average, Operation.minimum, Operation.maximum})
OPERATION_TEXT = {
    Operation.total: "Total of",
    Operation.average: "Average of",
    Operation.minimum: "Lowest",
    Operation.maximum: "Highest",
    Operation.count: "Number of rows",
    Operation.count_distinct: "Different values of",
}


class CalculationProblem(ValueError):
    """The request can't be calculated; the message tells the model how to fix it."""


def parse_number(text: str) -> Decimal | None:
    """"$1,234.50" -> 1234.50, "(12.00)" -> -12.00, "15%" -> 15; None if not a number."""
    value = text.strip()
    if not value:
        return None
    negative = value.startswith("(") and value.endswith(")")
    value = value.strip("()").strip()
    if value.startswith("-") and not value[1:2].isdigit():  # "-$12.50": sign before the currency
        negative, value = True, value[1:]
    value = CURRENCY.sub("", value).replace(",", "").removesuffix("%").strip()
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if not number.is_finite():
        return None
    return -number if negative else number


def parse_date(text: str) -> date | None:
    value = text.strip()
    if len(value) >= 10 and value[4] == "-" and value[7] == "-":
        value = value[:10]  # "2026-10-03 00:00:00" from Excel
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class Column:
    name: str
    kind: str  # "number", "date" or "text"
    money: bool
    percent: bool


def describe_columns(table: Table) -> tuple[Column, ...]:
    columns = []
    for index, name in enumerate(table.columns):
        cells = [row[index] for row in table.rows if row[index]]
        numbers = sum(parse_number(c) is not None for c in cells)
        dates = sum(parse_date(c) is not None for c in cells)
        kind = "text"
        if cells and numbers / len(cells) >= KIND_THRESHOLD:
            kind = "number"
        elif cells and dates / len(cells) >= KIND_THRESHOLD:
            kind = "date"
        money = kind == "number" and any(c.lstrip("(-").startswith(("$", "£", "€", "₹")) for c in cells)
        percent = kind == "number" and any(c.endswith("%") for c in cells)
        columns.append(Column(name=name, kind=kind, money=money, percent=percent))
    return tuple(columns)


def find_column(table: Table, wanted: str | None) -> int:
    """Index of the column the model named: exact (any case), else the only one containing it."""
    text = " ".join((wanted or "").split()).casefold()
    if not text:
        raise CalculationProblem("name a column")
    names = [name.casefold() for name in table.columns]
    if text in names:
        return names.index(text)
    partial = [i for i, name in enumerate(names) if text in name or name in text]
    if len(partial) == 1:
        return partial[0]
    raise CalculationProblem(f'no column called "{wanted}". Columns: {", ".join(table.columns)}')


def default_number_column(table: Table, columns: tuple[Column, ...]) -> int:
    """The column to add up when none was named: the only money column, else the only number column."""
    for wanted in (lambda c: c.money, lambda c: c.kind == "number"):
        found = [i for i, c in enumerate(columns) if wanted(c)]
        if len(found) == 1:
            return found[0]
    numbers = [table.columns[i] for i, c in enumerate(columns) if c.kind == "number"]
    if not numbers:
        raise CalculationProblem("this file has no number columns; use count or count_distinct")
    raise CalculationProblem(f"name the column to calculate: {', '.join(numbers)}")


def _matches(cell: str, wanted: str, kind: str) -> bool:
    if wanted in cell.casefold():
        return True
    if kind != "date":
        return False
    day = parse_date(cell)
    if day is None:
        return False
    if (month := MONTHS.get(wanted)) or (month := next((m for n, m in MONTHS.items() if n[:3] == wanted), None)):
        return day.month == month
    if match := YEAR_MONTH.match(wanted):
        return (day.year, day.month) == (int(match.group(1)), int(match.group(2)))
    return False


def _format(value: Decimal, column: Column | None, operation: Operation) -> str:
    if operation in (Operation.count, Operation.count_distinct):
        return f"{int(value):,}"
    rounded = value.quantize(CENT, rounding=ROUND_HALF_UP)
    if column is not None and column.money:
        sign = "-" if rounded < 0 else ""
        return f"{sign}${abs(rounded):,.2f}"
    text = f"{int(rounded):,}" if rounded == rounded.to_integral() else f"{rounded:,.2f}"
    return f"{text}%" if column is not None and column.percent else text


def _calculate(operation: Operation, cells: list[str]) -> tuple[Decimal | None, int]:
    """(result, cells skipped because they aren't numbers)."""
    if operation is Operation.count:
        return Decimal(len(cells)), 0
    if operation is Operation.count_distinct:
        return Decimal(len({c.casefold() for c in cells if c})), 0
    numbers = [n for n in (parse_number(c) for c in cells) if n is not None]
    skipped = sum(1 for c in cells if c) - len(numbers)
    if not numbers:
        return None, skipped
    if operation is Operation.total:
        return sum(numbers, Decimal(0)), skipped
    if operation is Operation.average:
        return sum(numbers, Decimal(0)) / len(numbers), skipped
    return (min(numbers) if operation is Operation.minimum else max(numbers)), skipped


def _short(text: str) -> str:
    return text if len(text) <= MAX_LABEL_CHARS else text[: MAX_LABEL_CHARS - 1] + "…"


def analyze(table: Table, operation: str, column: str | None = None, group_by: str | None = None,
            where_column: str | None = None, where_value: str | None = None, top: int | None = None,
            and_where_column: str | None = None, and_where_value: str | None = None) -> dict:
    """One calculation on the table, as a result the model and the evidence cards can use."""
    try:
        op = Operation(str(operation).strip().lower())
    except ValueError:
        raise CalculationProblem(f"operation must be one of: {', '.join(o.value for o in Operation)}") from None
    columns = describe_columns(table)
    if column:
        target = find_column(table, column)
    elif op in NUMERIC_OPERATIONS:
        target = default_number_column(table, columns)
    elif op is Operation.count_distinct:
        raise CalculationProblem("name the column whose different values to count")
    else:
        target = None
    if target is not None and op in NUMERIC_OPERATIONS and columns[target].kind != "number":
        raise CalculationProblem(f'"{table.columns[target]}" is not a number column; use count or count_distinct')
    group = find_column(table, group_by) if group_by else None
    rows = list(table.rows)
    conditions = []
    for name, value in ((where_column, where_value), (and_where_column, and_where_value)):
        if not (name or value):
            continue
        where = find_column(table, name)
        wanted = " ".join((value or "").split()).casefold()
        if not wanted:
            raise CalculationProblem("give a value with each where column")
        rows = [row for row in rows if _matches(row[where], wanted, columns[where].kind)]
        conditions.append(f'{table.columns[where]} matches "{_short(value or "")}"')
    filter_text = " and ".join(conditions) or None
    n_top = min(max(int(top or DEFAULT_TOP), 1), MAX_TOP)

    def cells(selected: list[tuple[str, ...]]) -> list[str]:
        return [row[target] for row in selected] if target is not None else ["x"] * len(selected)

    target_column = columns[target] if target is not None else None
    label = OPERATION_TEXT[op] + (f" {table.columns[target]}" if target is not None else "")
    scope = f" where {filter_text}" if filter_text else ""
    result: dict = {"file": table.name, "calculation": label, "filter": filter_text, "rows_used": len(rows)}

    if group is None:
        value, skipped = _calculate(op, cells(rows))
        text = _format(value, target_column, op) if value is not None else "no numbers to calculate"
        result |= {"value": text, "skipped_cells": skipped, "groups": []}
        result["summary"] = f"{label}{scope} in {table.name}: {text} (from {len(rows):,} rows)."
    else:
        buckets: dict[str, list[tuple[str, ...]]] = {}
        for row in rows:
            buckets.setdefault(row[group] or "(blank)", []).append(row)
        ranked = []
        skipped = 0
        for name, members in buckets.items():
            value, missed = _calculate(op, cells(members))
            skipped += missed
            if value is not None:
                ranked.append((value, name))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        groups = [{"group": _short(name), "value": _format(value, target_column, op)} for value, name in ranked[:n_top]]
        result |= {"group_by": table.columns[group], "groups": groups, "group_count": len(ranked),
                   "skipped_cells": skipped, "value": None}
        listed = "; ".join(f"{g['group']}: {g['value']}" for g in groups) or "no groups"
        result["summary"] = (f"{label} by {table.columns[group]}{scope} in {table.name}, highest first "
                             f"(top {len(groups)} of {len(ranked)}): {listed}.")
    if result["skipped_cells"]:
        result["summary"] += f" {result['skipped_cells']} cells were not numbers and were skipped."
    return result
