"""Checks code runs on a reading before the manager sees it.

They need no truth: an invoice's own numbers must agree, no line may appear
twice, and the date must be recent. Anything found is shown as a warning on the
Approve card so the manager looks twice at that invoice.

The duplicate, amount-due and date checks come from real invoice photos
(2026-12-02), where the model copied a header as a product line, read
quantities from the pack/size columns, and read "11/30/26" as 2025.
"""

from datetime import date, timedelta
from decimal import Decimal

from ..schemas.invoice import InvoiceExtraction, InvoiceLine

# Invoices round each line to the cent.
CENT = Decimal("0.01")
# A delivery invoice is recorded soon after it arrives; outside this window the
# year (or the whole date) was most likely misread.
MAX_DAYS_OLD = 60
MAX_DAYS_AHEAD = 7
# Without a subtotal, lines may exceed the amount due by a discount; more than
# this share of the amount due is treated as a misread, not a discount.
MAX_DISCOUNT_SHARE = Decimal("0.25")


def _line_problems(lines: list[InvoiceLine]) -> list[str]:
    return [
        f"{line.description}: {line.quantity} x {line.unit_price} != {line.line_total}"
        for line in lines
        if abs(line.quantity * line.unit_price - line.line_total) > CENT
    ]


def _total_problems(reading: InvoiceExtraction) -> list[str]:
    line_sum = sum((line.line_total for line in reading.lines), Decimal("0"))
    if reading.subtotal is not None:
        if abs(line_sum - reading.subtotal) > CENT:
            return [f"lines add up to {line_sum}, subtotal says {reading.subtotal}"]
        return []
    # No subtotal: the amount due adds delivery, surcharges and tax, so lines
    # below it are normal; a discount can put them a little above it (seen:
    # $121.55 of lines, $10 off, $111.55 due). Far above it means a misread.
    if line_sum - reading.total > reading.total * MAX_DISCOUNT_SHARE:
        return [f"lines add up to {line_sum}, more than the amount due {reading.total}"]
    return []


def _duplicate_problems(lines: list[InvoiceLine]) -> list[str]:
    first_seen: dict[tuple[Decimal, Decimal, Decimal], int] = {}
    problems = []
    for number, line in enumerate(lines, start=1):
        key = (line.quantity, line.unit_price, line.line_total)
        if key in first_seen:
            problems.append(
                f"lines {first_seen[key]} and {number} have the same quantity, price and total "
                f"({line.quantity} x {line.unit_price} = {line.line_total}); check one isn't read twice"
            )
        else:
            first_seen[key] = number
    return problems


def arithmetic_problems(reading: InvoiceExtraction) -> list[str]:
    """Number checks: each line, the lines against the subtotal or amount due, duplicates."""
    return [*_line_problems(reading.lines), *_total_problems(reading), *_duplicate_problems(reading.lines)]


def date_problems(invoice_date: str, today: date) -> list[str]:
    try:
        day = date.fromisoformat(invoice_date.strip())
    except ValueError:
        return [f"invoice date {invoice_date!r} isn't a YYYY-MM-DD date"]
    if day < today - timedelta(days=MAX_DAYS_OLD):
        return [f"invoice date {day} is {(today - day).days} days ago; check the year"]
    if day > today + timedelta(days=MAX_DAYS_AHEAD):
        return [f"invoice date {day} is {(day - today).days} days ahead; check the year"]
    return []


def reading_problems(reading: InvoiceExtraction, today: date) -> list[str]:
    """Every check the Approve card shows."""
    return [*arithmetic_problems(reading), *date_problems(reading.invoice_date, today)]
