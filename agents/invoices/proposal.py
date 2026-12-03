"""Turn a reading into the proposal the manager approves: nothing is saved here.

Each line gets an ingredient (code match, else a model suggestion, else none),
grams (units.py) and a price check against the cost on file (prices.py). A line
is "ready" only when ingredient and grams are known.
"""

from collections.abc import Callable
from datetime import date

from ..schemas.inventory import Ingredient, plain_decimal
from ..schemas.invoice import InvoiceExtraction, InvoiceLine, InvoiceProposal, ProposalInvoice, ProposalLine
from .checks import reading_problems
from .matching import code_match
from .prices import price_check, price_summary
from .units import to_grams

# The backend receipt service needs the ingredient's exact stock unit.
STOCK_UNIT = "grams"

Suggest = Callable[[dict[int, str]], dict[int, Ingredient]]


def _text(value) -> str | None:
    return None if value is None else plain_decimal(value)


def _proposal_line(number: int, line: InvoiceLine, ingredient: Ingredient | None, suggested: bool) -> ProposalLine:
    grams, conversion, status = None, "Not one of this restaurant's ingredients; not added to stock.", "skip"
    price = None
    if ingredient is not None and ingredient.unit != STOCK_UNIT:
        conversion, status = f"{ingredient.name} is stocked in {ingredient.unit}, not grams; enter it by hand.", "needs_quantity"
    elif ingredient is not None:
        result = to_grams(line.quantity, line.unit, line.description)
        grams, conversion = _text(result.grams), result.text
        status = "ready" if result.grams is not None else "needs_quantity"
        price = price_check(line.line_total, result.grams, ingredient.unit_cost)
    return ProposalLine(
        line=number,
        description=line.description,
        quantity=plain_decimal(line.quantity),
        unit=line.unit,
        unit_price=plain_decimal(line.unit_price),
        line_total=plain_decimal(line.line_total),
        match="none" if ingredient is None else ("suggested" if suggested else "matched"),
        ingredient_id=None if ingredient is None else ingredient.id,
        ingredient_name=None if ingredient is None else ingredient.name,
        grams=grams,
        conversion=conversion,
        status=status,
        price=price,
    )


def _summary(reading: InvoiceExtraction, lines: list[ProposalLine], checks: list[str]) -> str:
    counts = {status: sum(line.status == status for line in lines) for status in ("ready", "needs_quantity", "skip")}
    parts = [f"{counts['ready']} ready"]
    if counts["needs_quantity"]:
        parts.append(f"{counts['needs_quantity']} need{'s' if counts['needs_quantity'] == 1 else ''} a quantity")
    if counts["skip"]:
        parts.append("1 not a stock item" if counts["skip"] == 1 else f"{counts['skip']} not stock items")
    text = (
        f"Read {len(lines)} line{'s' if len(lines) != 1 else ''} from {reading.supplier} invoice "
        f"{reading.invoice_number} (${reading.total:,.2f}): {', '.join(parts)}."
    )
    if checks:
        text += " Some of the reading looks wrong; check the warnings."
    prices = price_summary(line.price for line in lines)
    return f"{text} {prices}" if prices else text


def build_proposal(
    reading: InvoiceExtraction,
    ingredients: list[Ingredient],
    suggest: Suggest,
    *,
    proposal_id: str,
    model_name: str,
    seconds: float,
    today: date,
) -> InvoiceProposal:
    numbered = list(enumerate(reading.lines, start=1))
    matched = {number: code_match(line.description, ingredients) for number, line in numbered}
    unmatched = {number: line.description for number, line in numbered if matched[number] is None}
    suggested = suggest(unmatched) if unmatched else {}
    lines = [
        _proposal_line(number, line, matched[number] or suggested.get(number), number in suggested)
        for number, line in numbered
    ]
    checks = reading_problems(reading, today)
    return InvoiceProposal(
        proposal_id=proposal_id,
        invoice=ProposalInvoice(
            supplier=reading.supplier,
            invoice_number=reading.invoice_number,
            invoice_date=reading.invoice_date,
            subtotal=_text(reading.subtotal),
            tax=_text(reading.tax),
            total=plain_decimal(reading.total),
        ),
        lines=lines,
        checks=checks,
        summary=_summary(reading, lines, checks),
        model=model_name,
        seconds=round(seconds, 2),
    )
