"""Checks code runs on a reading before the manager sees it.

They need no truth: an invoice's own numbers must agree. Anything found is shown
as a warning on the Approve card so the manager looks twice at that invoice.
"""

from decimal import Decimal

from ..schemas.invoice import InvoiceExtraction

# Invoices round each line to the cent.
CENT = Decimal("0.01")


def arithmetic_problems(reading: InvoiceExtraction) -> list[str]:
    """What code can check without knowing the truth: lines and totals must add up.

    This is the check the real feature would run before showing a reading to
    the manager; anything it finds is flagged for a human to correct.
    """
    problems = [
        f"{line.description}: {line.quantity} x {line.unit_price} != {line.line_total}"
        for line in reading.lines
        if abs(line.quantity * line.unit_price - line.line_total) > CENT
    ]
    # Only against a printed subtotal: the amount due also includes delivery
    # charges, discounts and tax, which aren't lines, so comparing lines with it
    # would raise false alarms (seen live when the model left the subtotal out).
    line_sum = sum((line.line_total for line in reading.lines), Decimal("0"))
    if reading.subtotal is not None and abs(line_sum - reading.subtotal) > CENT:
        problems.append(f"lines add up to {line_sum}, subtotal says {reading.subtotal}")
    return problems
