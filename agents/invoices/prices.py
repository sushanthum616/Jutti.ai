"""Price-change alerts: this invoice's price per kg vs the ingredient's cost on file.

The backend keeps one cost per ingredient (`unit_cost`, dollars per gram); that
is the price the restaurant's costing already assumes. A delivery that costs
noticeably more or less per kg is worth a look before approving. Pure code, no
model: the invoice amount and grams were already checked and converted.

Nothing is saved here; updating the cost on file is a separate, later decision.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from ..schemas.invoice import PriceCheck

# A change of at least this much, either way, is flagged on the Approve card.
PRICE_ALERT_PERCENT = Decimal("10")
GRAMS_PER_KG = Decimal("1000")
CENT = Decimal("0.01")
TENTH = Decimal("0.1")


def _money(value: Decimal) -> str:
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def price_check(line_total: Decimal, grams: Decimal | None, unit_cost: Decimal) -> PriceCheck | None:
    """None when either side has no price: no cost on file, unknown weight, or a free/credit line."""
    if grams is None or grams <= 0 or unit_cost <= 0 or line_total <= 0:
        return None
    invoice_per_kg = line_total / grams * GRAMS_PER_KG
    on_file_per_kg = unit_cost * GRAMS_PER_KG
    change = (invoice_per_kg - on_file_per_kg) / on_file_per_kg * 100
    shown = change.quantize(TENTH, rounding=ROUND_HALF_UP)
    direction = "same" if shown == 0 else ("up" if shown > 0 else "down")
    invoice_text, on_file_text = _money(invoice_per_kg), _money(on_file_per_kg)
    if direction == "same":
        text = f"Same price as on file (${on_file_text}/kg)."
    else:
        text = f"Price {direction} {abs(shown)}%: ${invoice_text}/kg on this invoice vs ${on_file_text}/kg on file."
    return PriceCheck(
        invoice_per_kg=invoice_text,
        on_file_per_kg=on_file_text,
        change_percent=str(shown),
        direction=direction,
        alert=abs(change) >= PRICE_ALERT_PERCENT,
        text=text,
    )


def price_summary(checks: Iterable[PriceCheck | None]) -> str:
    """'Prices: 1 up, 1 down vs the cost on file.' counting alerts only; '' when there are none."""
    alerts = [check for check in checks if check is not None and check.alert]
    counts = [(n, word) for word in ("up", "down") if (n := sum(c.direction == word for c in alerts))]
    if not counts:
        return ""
    return "Prices: " + ", ".join(f"{n} {word}" for n, word in counts) + " vs the cost on file."
