import json
from datetime import date
from decimal import Decimal

from langchain_core.messages import BaseMessage, ToolMessage
from pydantic import ValidationError

from .schemas.assistant import Evidence
from .schemas.inventory import StockLevels
from .schemas.sales import SalesSummary

# The frontend only accepts links to its workspace pages (contracts.ts internalHref:
# /, /inventory, /finance, /forecast, /menu, /orders). The page with real sales,
# /dashboard/live, is not on that list yet, so sales evidence links to /finance.
SALES_EVIDENCE_HREF = "/finance"
STOCK_EVIDENCE_HREF = "/inventory"
# A full stock listing can have many ingredients; the cards stay readable.
MAX_STOCK_EVIDENCE = 10


def format_date_range(start: date, end: date) -> str:
    """'Jan 15, 2026', 'Sep 1 – Sep 30, 2026', or 'Dec 29, 2025 – Jan 4, 2026'."""

    def day(d: date) -> str:
        return f"{d:%b} {d.day}"

    if start == end:
        return f"{day(start)}, {start.year}"
    if start.year == end.year:
        return f"{day(start)} – {day(end)}, {end.year}"
    return f"{day(start)}, {start.year} – {day(end)}, {end.year}"


def format_money(amount: str, currency: str) -> str:
    return f"${amount}" if currency == "USD" else f"{amount} {currency}"


def format_quantity(quantity: Decimal) -> str:
    """5000.0000 -> '5,000'; 2.5000 -> '2.5'; never rounds away saved precision."""
    text = f"{quantity:,.4f}".rstrip("0").rstrip(".")
    return text or "0"


def _stock_evidence(tool: str, levels: StockLevels) -> list[Evidence]:
    """Active ingredients first, then ingredients with no saved balance, then inactive ones."""

    def card(label: str, value: str) -> Evidence:
        return Evidence(tool=tool, label=label, value=value, href=STOCK_EVIDENCE_HREF)

    def on_hand(item) -> Evidence:
        suffix = "" if item.active else " (inactive)"
        return card(f"{item.ingredient} · on hand{suffix}", f"{format_quantity(item.quantity_on_hand)} {item.unit}")

    cards = [
        *[on_hand(item) for item in levels.items if item.active],
        # A missing balance is not zero stock, so it gets its own wording.
        *[card(f"{name} · on hand", "No saved balance") for name in levels.without_balance],
        *[on_hand(item) for item in levels.items if not item.active],
    ]
    if len(cards) <= MAX_STOCK_EVIDENCE:
        return cards
    shown = cards[: MAX_STOCK_EVIDENCE - 1]
    return [*shown, card("More ingredients", f"{len(cards) - len(shown)} not shown")]


def _sales_evidence(tool: str, summary: SalesSummary) -> list[Evidence]:
    period = format_date_range(summary.start_date, summary.end_date)
    revenue = format_money(f"{summary.sales_revenue:,.2f}", summary.currency)
    return [
        Evidence(
            tool=tool,
            label=f"Completed orders · {period}",
            value=str(summary.completed_order_count),
            href=SALES_EVIDENCE_HREF,
        ),
        Evidence(
            tool=tool,
            label=f"Sales revenue · {period}",
            value=revenue,
            href=SALES_EVIDENCE_HREF,
        ),
    ]


def _evidence_for(message: ToolMessage) -> list[Evidence]:
    if not message.name:
        return []
    try:
        result = json.loads(message.content)
    except (TypeError, ValueError):
        return []
    # Recognized by shape, not tool name: error results and anything that isn't
    # a valid tool result are not facts.
    try:
        return _sales_evidence(message.name, SalesSummary.model_validate(result))
    except ValidationError:
        pass
    try:
        return _stock_evidence(message.name, StockLevels.model_validate(result))
    except ValidationError:
        return []


def build_evidence(messages: list[BaseMessage]) -> list[Evidence]:
    """Evidence from the tool results in a run, in call order, without duplicates.

    Evidence comes from what the tools actually returned, not from the model's
    text, so every number shown next to an answer traces back to the backend.
    """
    evidence: list[Evidence] = []
    for message in messages:
        if not isinstance(message, ToolMessage):
            continue
        # Skip facts already shown by an earlier call (the model sometimes repeats
        # a call), but keep identical-looking cards within one result: two
        # ingredients can share a name.
        earlier = list(evidence)
        evidence.extend(item for item in _evidence_for(message) if item not in earlier)
    return evidence
