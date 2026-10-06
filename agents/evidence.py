import json
from datetime import date

from langchain_core.messages import BaseMessage, ToolMessage
from pydantic import ValidationError

from .schemas.assistant import Evidence
from .schemas.sales import SalesSummary

# The frontend only accepts links to its workspace pages (contracts.ts internalHref:
# /, /inventory, /finance, /forecast, /menu, /orders). The page with real sales,
# /dashboard/live, is not on that list yet, so sales evidence links to /finance.
SALES_EVIDENCE_HREF = "/finance"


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
        summary = SalesSummary.model_validate(result)
    except (TypeError, ValueError, ValidationError):
        # Error results and anything that isn't a valid sales summary are not facts.
        return []
    return _sales_evidence(message.name, summary)


def build_evidence(messages: list[BaseMessage]) -> list[Evidence]:
    """Evidence from the tool results in a run, in call order, without duplicates.

    Evidence comes from what the tools actually returned, not from the model's
    text, so every number shown next to an answer traces back to the backend.
    """
    evidence: list[Evidence] = []
    for message in messages:
        if not isinstance(message, ToolMessage):
            continue
        for item in _evidence_for(message):
            if item not in evidence:
                evidence.append(item)
    return evidence
