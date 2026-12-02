from decimal import Decimal

import pytest

from agents.evals.invoice_cases import INVOICES, INVOICES_BY_ID, STYLES
from agents.evals.invoice_eval import (
    arithmetic_problems,
    grade,
    match_lines,
    summarize,
)
from agents.evals.invoice_render import IMAGES_DIR, RENDERERS
from agents.schemas.invoice import InvoiceExtraction


def truth(invoice_id: str) -> InvoiceExtraction:
    return INVOICES_BY_ID[invoice_id].truth()


def with_changes(extraction: InvoiceExtraction, **changes) -> InvoiceExtraction:
    return extraction.model_copy(update=changes)


def change_line(extraction: InvoiceExtraction, index: int, **changes) -> InvoiceExtraction:
    lines = list(extraction.lines)
    lines[index] = lines[index].model_copy(update=changes)
    return with_changes(extraction, lines=lines)


# --- the cases themselves ---------------------------------------------------


def test_ten_invoices_one_per_style_with_unique_ids():
    assert len(INVOICES) == 10
    assert {invoice.style for invoice in INVOICES} == set(STYLES) == set(RENDERERS)
    assert len(INVOICES_BY_ID) == len(INVOICES)


@pytest.mark.parametrize("invoice", INVOICES, ids=lambda invoice: invoice.id)
def test_truth_adds_up(invoice):
    extraction = invoice.truth()
    assert extraction.subtotal == sum(line.line_total for line in extraction.lines)
    assert extraction.total == extraction.subtotal - invoice.discount + invoice.delivery + extraction.tax
    assert arithmetic_problems(extraction) == []


@pytest.mark.parametrize("invoice", INVOICES, ids=lambda invoice: invoice.id)
def test_rendered_page_shows_every_graded_value(invoice):
    page = RENDERERS[invoice.style](invoice).lower()
    assert invoice.invoice_number.lower() in page
    assert f"{invoice.total:,.2f}" in page or f"{invoice.total:.2f}" in page
    for line in invoice.lines:
        assert line.description.lower().replace("&", "&amp;") in page
        assert f"{line.line_total:.2f}" in page.replace(",", "")
        assert f"{line.unit_price:.2f}" in page


@pytest.mark.parametrize("invoice", INVOICES, ids=lambda invoice: invoice.id)
def test_committed_image_exists(invoice):
    assert (IMAGES_DIR / f"{invoice.id}-{invoice.style}.png").is_file()


# --- grading ------------------------------------------------------------------


def test_exact_reading_is_perfect():
    result = grade(INVOICES_BY_ID["inv02"], truth("inv02"))
    assert result.perfect
    assert result.lines_correct == result.lines_expected == 6
    assert result.missed == [] and result.extra == []


def test_description_match_ignores_case_and_punctuation():
    reading = change_line(truth("inv01"), 2, description="GARLIC PEELED")
    result = grade(INVOICES_BY_ID["inv01"], reading)
    assert result.lines_correct == 5


def test_wrong_quantity_is_a_line_error_not_a_missed_line():
    reading = change_line(truth("inv03"), 1, quantity=Decimal("12"))  # ordered, not shipped
    result = grade(INVOICES_BY_ID["inv03"], reading)
    assert result.lines_correct == 3
    assert result.missed == []
    assert not result.perfect
    assert any("quantity" in error for error in result.line_errors)


def test_missing_and_invented_lines_are_counted():
    reading = truth("inv01")
    invented = reading.lines[0].model_copy(update={"description": "Delivery charge"})
    reading = with_changes(reading, lines=[*reading.lines[1:], invented])
    result = grade(INVOICES_BY_ID["inv01"], reading)
    assert result.missed == ["Yellow onions"]
    assert result.extra == ["Delivery charge"]
    assert result.lines_correct == 4


def test_unit_is_not_graded_when_the_invoice_prints_none():
    reading = change_line(truth("inv10"), 0, unit="pack")
    assert grade(INVOICES_BY_ID["inv10"], reading).perfect


def test_unit_match_ignores_spacing_and_case():
    reading = change_line(truth("inv02"), 0, unit="Bag 10kg")
    assert grade(INVOICES_BY_ID["inv02"], reading).perfect


def test_wrong_unit_counts_when_printed():
    reading = change_line(truth("inv02"), 0, unit="kg")
    assert grade(INVOICES_BY_ID["inv02"], reading).lines_correct == 5


def test_header_fields_are_graded():
    reading = with_changes(truth("inv01"), invoice_date="2026-11-22", total=Decimal("47.00"))
    result = grade(INVOICES_BY_ID["inv01"], reading)
    assert not result.date_correct
    assert not result.total_correct
    assert result.number_correct


def test_no_reading_grades_as_all_missed():
    result = grade(INVOICES_BY_ID["inv01"], None)
    assert result.lines_correct == 0
    assert len(result.missed) == 5
    assert not result.perfect


def test_match_lines_pairs_each_truth_line_once():
    reading = truth("inv05")
    duplicate = with_changes(reading, lines=[reading.lines[0], reading.lines[0]])
    pairs = match_lines(reading.lines, duplicate.lines)
    assert [truth_i for truth_i, _ in pairs] == [0]


# --- the code check that runs after the model ---------------------------------


def test_arithmetic_check_catches_a_misread_price():
    reading = change_line(truth("inv01"), 0, unit_price=Decimal("1.70"))
    problems = arithmetic_problems(reading)
    assert problems and "Yellow onions" in problems[0]


def test_arithmetic_check_catches_a_dropped_line():
    reading = truth("inv08")
    reading = with_changes(reading, lines=reading.lines[:-1])
    assert any("subtotal" in problem for problem in arithmetic_problems(reading))


def test_summary_applies_the_go_thresholds():
    perfect = [grade(invoice, invoice.truth()) for invoice in INVOICES]
    summary = summarize(perfect)
    assert summary["line_accuracy"] == 1.0
    assert summary["totals_correct"] == 10
    assert summary["go"] is True

    flawed = [grade(invoice, None) for invoice in INVOICES]
    assert summarize(flawed)["go"] is False


def test_without_a_subtotal_the_amount_due_is_not_compared():
    # Delivery, discounts and tax aren't lines, so lines vs amount due proves nothing.
    reading = with_changes(truth("inv02"), subtotal=None)  # 294.10 of lines, 306.10 due
    assert arithmetic_problems(reading) == []
