"""Checks on an invoice reading that need no truth (agents/invoices/checks.py).

Each case below is a mistake qwen3.5:9b made on a real invoice photo
(2026-12-02): a header copied as a product line, quantities read from the
pack/size columns with no subtotal read, and a two-digit year read as the wrong year.
"""

from datetime import date
from decimal import Decimal

import pytest

from agents.evals.invoice_cases import INVOICES
from agents.invoices.checks import arithmetic_problems, date_problems, reading_problems
from agents.schemas.invoice import InvoiceExtraction, InvoiceLine

TODAY = date(2026, 12, 2)


def line(description: str, quantity: str, price: str, total: str) -> InvoiceLine:
    return InvoiceLine(
        description=description, quantity=Decimal(quantity), unit="CS",
        unit_price=Decimal(price), line_total=Decimal(total),
    )


def reading(lines: list[InvoiceLine], total: str, subtotal: str | None = None, day: str = "2026-11-30") -> InvoiceExtraction:
    return InvoiceExtraction(
        supplier="Sample Foods", invoice_number="INV-1", invoice_date=day, lines=lines,
        subtotal=Decimal(subtotal) if subtotal else None, total=Decimal(total),
    )


# --- lines against the amount due, when no subtotal was read --------------------


def test_lines_adding_up_to_more_than_the_amount_due_are_flagged():
    # Performance Foodservice: quantities from the wrong columns, subtotal not read.
    misread = reading([line("Yogurt tub", "16", "46.44", "743.04"), line("Onion", "6", "19.98", "119.88")], total="664.14")
    problems = arithmetic_problems(misread)
    assert problems == ["lines add up to 862.92, more than the amount due 664.14"]


def test_lines_below_the_amount_due_are_fine_without_a_subtotal():
    # Delivery charges, surcharges and tax make the amount due bigger than the lines.
    ok = reading([line("Onion", "6", "19.98", "119.88")], total="136.88")
    assert arithmetic_problems(ok) == []


def test_a_discount_without_a_subtotal_is_not_flagged():
    # Sample discount invoice read by the 9B without its subtotal: $10 off $121.55.
    ok = reading([line("Rice", "1", "121.55", "121.55")], total="111.55")
    assert arithmetic_problems(ok) == []


def test_a_printed_subtotal_is_still_the_comparison_when_read():
    # Discount invoice: lines above the amount due are normal when the subtotal agrees.
    ok = reading([line("Onion", "6", "19.98", "119.88")], subtotal="119.88", total="110.00")
    assert arithmetic_problems(ok) == []


# --- the same line read twice ----------------------------------------------------


def test_two_lines_with_the_same_numbers_are_flagged():
    # Sysco: the "WILL CALL HOURS" header was given the sour cream's numbers.
    doubled = reading(
        [line("WILL CALL HOURS 8AM TO 4:30PM", "1", "39.99", "39.99"),
         line("DAISY CREAM SOUR PURE POUCH", "1", "39.99", "39.99"),
         line("SYS CLS CHICKEN LEG", "2", "45.92", "91.84")],
        total="171.82",
    )
    problems = arithmetic_problems(doubled)
    assert problems == ["lines 1 and 2 have the same quantity, price and total (1 x 39.99 = 39.99); check one isn't read twice"]


def test_same_price_with_different_quantities_is_not_a_duplicate():
    ok = reading([line("Rice", "1", "39.99", "39.99"), line("Flour", "2", "39.99", "79.98")], total="119.97")
    assert arithmetic_problems(ok) == []


# --- invoice date ------------------------------------------------------------------


@pytest.mark.parametrize("day", ["2026-11-30", "2026-10-03", "2026-12-09"])
def test_recent_dates_pass(day):
    assert date_problems(day, TODAY) == []


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("2025-11-30", "invoice date 2025-11-30 is 367 days ago; check the year"),
        ("2024-11-16", "invoice date 2024-11-16 is 746 days ago; check the year"),
        ("2027-11-30", "invoice date 2027-11-30 is 363 days ahead; check the year"),
        ("11/30/26", "invoice date '11/30/26' isn't a YYYY-MM-DD date"),
    ],
)
def test_dates_far_from_today_or_unreadable_are_flagged(day, expected):
    assert date_problems(day, TODAY) == [expected]


def test_reading_problems_combines_numbers_and_date():
    wrong_year = reading([line("Onion", "6", "19.98", "119.88")], total="119.88", day="2025-11-30")
    assert reading_problems(wrong_year, TODAY) == ["invoice date 2025-11-30 is 367 days ago; check the year"]


@pytest.mark.parametrize("invoice", INVOICES, ids=lambda invoice: invoice.id)
def test_sample_invoices_raise_no_warning_on_expo_day(invoice):
    assert reading_problems(invoice.truth(), date(2026, 12, 5)) == []
