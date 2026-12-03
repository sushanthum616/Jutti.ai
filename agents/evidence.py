import json

from langchain_core.messages import BaseMessage, ToolMessage
from pydantic import ValidationError

from .schemas.assistant import Evidence
from .formatting import format_date_range, format_money, format_quantity
from .schemas.dishes import TopDishes
from .schemas.files import FileCalculation
from .schemas.inventory import StockLevels
from .schemas.readiness import DemandForecast, ForecastShortages
from .schemas.sales import SalesComparison, SalesSummary
from .schemas.waste import IngredientWaste

# Evidence opens the live pages, not the illustrative demo screens
# (/finance and /inventory show sample data that contradicts real answers).
SALES_EVIDENCE_HREF = "/dashboard/live"
STOCK_EVIDENCE_HREF = "/inventory/live"
# There is no waste page yet; waste cards open the same inventory page as stock.
WASTE_EVIDENCE_HREF = STOCK_EVIDENCE_HREF
# A full stock listing can have many ingredients; the cards stay readable.
MAX_STOCK_EVIDENCE = 10
LEDGER_STATUS_TEXT = {
    "unknown_stock": "No saved stock or ledger",
    "uninitialized": "Not set up (saved balance only)",
    "reconciled": "Matches saved stock",
}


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


def _comparison_evidence(tool: str, comparison: SalesComparison) -> list[Evidence]:
    """Both revenues and the change, all from the tool's own numbers."""

    def revenue(side: SalesSummary) -> Evidence:
        period = format_date_range(side.start_date, side.end_date)
        value = format_money(f"{side.sales_revenue:,.2f}", side.currency)
        return Evidence(tool=tool, label=f"Sales revenue · {period}", value=value, href=SALES_EVIDENCE_HREF)

    change = comparison.revenue_change
    sign = "+" if change > 0 else "-" if change < 0 else ""
    amount = sign + format_money(f"{abs(change):,.2f}", comparison.current.currency)
    percent = comparison.revenue_change_percent
    value = amount if percent is None else f"{amount} ({percent:+}%)"
    return [
        revenue(comparison.current),
        revenue(comparison.previous),
        # Labelled with its period: a briefing compares yesterday and this week,
        # and two cards both called "Revenue change" can't be told apart.
        Evidence(
            tool=tool,
            label=f"Revenue change · {format_date_range(comparison.current.start_date, comparison.current.end_date)}",
            value=value,
            href=SALES_EVIDENCE_HREF,
        ),
    ]


def _waste_evidence(tool: str, waste: IngredientWaste) -> list[Evidence]:
    """Gross waste for the dates, the entries behind it, and the current ledger state."""
    name = waste.name + ("" if waste.is_active else " (inactive)")
    period = format_date_range(waste.start_date, waste.end_date)

    def card(label: str, value: str) -> Evidence:
        return Evidence(tool=tool, label=f"{name} · {label}", value=value, href=WASTE_EVIDENCE_HREF)

    gross_label = f"gross recorded waste (before corrections) · {period}"
    ledger = waste.reconciliation
    ledger_text = LEDGER_STATUS_TEXT.get(ledger.status) or (
        f"Differs from saved stock by {format_quantity(ledger.difference)} {waste.unit}"
    )
    if waste.coverage == "ledger_unavailable":
        # Missing is not zero: without a ledger there is no figure to show.
        return [card(gross_label, "Not available (no stock ledger)"), card("stock ledger", ledger_text)]

    entries = str(waste.qualifying_waste_operation_count)
    if waste.reversed_qualifying_waste_count:
        entries += f" ({waste.reversed_qualifying_waste_count} reversed in current records)"
    return [
        card(gross_label, f"{format_quantity(waste.gross_recorded_waste_quantity)} {waste.unit}"),
        card(f"original waste entries · {period}", entries),
        card("stock ledger", ledger_text),
    ]


FORECAST_EVIDENCE_HREF = "/forecast"


def _forecast_shortage_evidence(tool: str, result: ForecastShortages) -> list[Evidence]:
    """The forecast window, then each short ingredient with its need and saved stock."""
    period = format_date_range(result.first_day, result.last_day)
    # Values stay short (the panel sizes its value column to fit); details go in the label.
    dishes = f"{result.dishes_planned} dish{'es' if result.dishes_planned != 1 else ''}"
    cards = [Evidence(tool=tool, label=f"Research demand forecast · {period}", value=dishes,
                      href=FORECAST_EVIDENCE_HREF)]
    for item in result.short[: MAX_STOCK_EVIDENCE - 1]:
        cards.append(Evidence(
            tool=tool,
            label=(f"{item.ingredient} · short by {result.last_day:%a} (needs "
                   f"{format_quantity(item.needed)}, has {format_quantity(item.on_hand)} {item.unit})"),
            value=f"{format_quantity(item.short_by)} {item.unit}",
            href=STOCK_EVIDENCE_HREF,
        ))
    if not result.short:
        cards.append(Evidence(tool=tool, label=f"Short ingredients · {period}", value="None",
                              href=STOCK_EVIDENCE_HREF))
    return cards


def _dish_evidence(tool: str, result: TopDishes) -> list[Evidence]:
    """One card per ranked dish (units sold), then the range total; values stay short."""
    cards = [
        Evidence(
            tool=tool,
            label=f"#{d.rank} {d.dish} · {result.period} ({d.orders} order{'s' if d.orders != 1 else ''})",
            value=f"{d.units_sold} sold",
            href=SALES_EVIDENCE_HREF,
        )
        for d in result.dishes
    ]
    cards.append(Evidence(
        tool=tool,
        label=f"Sales revenue · {result.period} ({result.dishes_sold} different dishes sold)",
        value=format_money(f"{result.sales_revenue:,.2f}", result.currency),
        href=SALES_EVIDENCE_HREF,
    ))
    return cards
def _demand_evidence(tool: str, result: DemandForecast) -> list[Evidence]:
    """One card per forecast day: predicted portions, with the same weekday a week earlier."""
    return [
        Evidence(tool=tool,
                 label=(f"Forecast · {day.date:%a}, {day.date:%b} {day.date.day} "
                        f"(week before: {day.same_weekday_last_week})"),
                 value=f"{day.predicted_portions} portions",
                 href=FORECAST_EVIDENCE_HREF)
        for day in result.days
    ]


# File figures come from the manager's own upload; there is no app page to open.
FILE_EVIDENCE_HREF = ""


def _file_evidence(tool: str, result: FileCalculation) -> list[Evidence]:
    """The calculation's result (or each group's), labelled with the file and filter."""
    scope = f" · {result.filter}" if result.filter else ""
    if not result.groups:
        return [Evidence(tool=tool, label=f"{result.file} · {result.calculation}{scope} ({result.rows_used:,} rows)",
                         value=result.value or "No numbers", href=FILE_EVIDENCE_HREF)]
    return [
        Evidence(tool=tool, label=f"{result.file} · {result.calculation} · {result.group_by}: {g.group}{scope}",
                 value=g.value, href=FILE_EVIDENCE_HREF)
        for g in result.groups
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
        return _comparison_evidence(message.name, SalesComparison.model_validate(result))
    except ValidationError:
        pass
    try:
        return _stock_evidence(message.name, StockLevels.model_validate(result))
    except ValidationError:
        pass
    try:
        return _waste_evidence(message.name, IngredientWaste.model_validate(result))
    except ValidationError:
        pass
    try:
        return _forecast_shortage_evidence(message.name, ForecastShortages.model_validate(result))
    except ValidationError:
        pass
    try:
        return _dish_evidence(message.name, TopDishes.model_validate(result))
    except ValidationError:
        pass
    try:
        return _demand_evidence(message.name, DemandForecast.model_validate(result))
    except ValidationError:
        pass
    try:
        return _file_evidence(message.name, FileCalculation.model_validate(result))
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
