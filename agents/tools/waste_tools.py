"""Recorded ingredient waste, read-only (docs/inventory-audit-handoff.md).

The model names an ingredient and explicit dates. The restaurant comes from
configuration and the ingredient ID from the backend's own ingredient list,
never from the model. A report without a stock ledger is "can't be reported",
never zero.
"""

import logging

import httpx
from langchain_core.tools import tool
from pydantic import ValidationError

from ..formatting import format_date_range, format_quantity
from ..schemas.waste import IngredientWaste, WasteReport
from .backend import BackendFailure, get_json, invalid_request, restaurant_id, unavailable
from .inventory_tools import (
    MAX_INGREDIENT_QUERY_CHARS,
    MIN_INGREDIENT_QUERY_CHARS,
    SERVICE,
    fetch_ingredients,
    matching_ingredients,
)

logger = logging.getLogger(__name__)

DATA_NAME = "Waste data"
INVALID_DATES_DETAIL = (
    "Dates must be real calendar dates formatted YYYY-MM-DD, with first_day "
    "on or before last_day, spanning at most 366 days."
)
MISSING_DATES_DETAIL = (
    "Call the tool again with both first_day and last_day, formatted YYYY-MM-DD. "
    "For a single day, use the same date for both."
)
NOT_FOUND = {"Ingredient not found.": "that ingredient was not found for this restaurant"}


def _entries(count: int) -> str:
    return f"{count} original waste {'entry' if count == 1 else 'entries'}"


def _ledger_sentence(report: WasteReport) -> str:
    """The current saved-balance-versus-ledger state, which is not tied to the dates."""
    ledger = report.reconciliation
    unit = report.unit
    if ledger.status == "reconciled":
        return "Saved stock matches the stock ledger."
    return (
        f"Warning: saved stock ({format_quantity(ledger.quantity_on_hand)} {unit}) differs from the "
        f"stock ledger ({format_quantity(ledger.ledger_quantity)} {unit}) by "
        f"{format_quantity(ledger.difference)} {unit}."
    )


def summarize(report: WasteReport) -> str:
    name = report.name + ("" if report.is_active else " (inactive)")
    period = format_date_range(report.start_date, report.end_date)
    unit = report.unit
    ledger = report.reconciliation

    if report.coverage == "ledger_unavailable":
        if ledger.status == "uninitialized":
            why = (f"it has a saved balance of {format_quantity(ledger.quantity_on_hand)} {unit}, "
                   "but no stock movements")
        else:
            why = "no saved balance or stock movements are recorded"
        return (f"{name}: waste can't be reported for {period} because no stock ledger is "
                f"recorded for this ingredient ({why}).")

    count = report.qualifying_waste_operation_count
    if count == 0:
        facts = (f"{name}: no original waste entries were recorded {period} "
                 f"(gross recorded waste 0 {unit}).")
    else:
        gross = format_quantity(report.gross_recorded_waste_quantity)
        facts = (f"{name}: {gross} {unit} gross recorded waste (before corrections) from "
                 f"{_entries(count)} recorded {period}")
        reversed_count = report.reversed_qualifying_waste_count
        if reversed_count:
            # Reversals never reduce the gross figure; they're reported alongside it.
            verb = "was" if reversed_count == 1 else "were"
            facts += f"; {reversed_count} of those entries {verb} reversed in current records"
        facts += "."
    return f"{facts} {_ledger_sentence(report)}"


def _resolve_ingredient(query: str, scope: int, client: httpx.Client | None) -> int:
    """The one matching ingredient's ID. Raises BackendFailure instead of guessing."""
    matched = matching_ingredients(query, fetch_ingredients(scope, client, DATA_NAME))
    if not matched:
        raise BackendFailure(
            unavailable(DATA_NAME, f"no ingredient matching '{query}' is recorded for this restaurant")
        )
    if len(matched) > 1:
        names = ", ".join(ingredient.name for ingredient in matched)
        raise BackendFailure(unavailable(
            DATA_NAME,
            f"more than one ingredient matches '{query}' ({names}); ask the user which one they mean",
        ))
    return matched[0].id


def waste_report_for(
    ingredient: str | None, first_day: str | None, last_day: str | None, client: httpx.Client | None = None
) -> dict:
    query = (ingredient or "").strip()
    if not MIN_INGREDIENT_QUERY_CHARS <= len(query) <= MAX_INGREDIENT_QUERY_CHARS:
        return invalid_request(
            f"ingredient must be {MIN_INGREDIENT_QUERY_CHARS} to {MAX_INGREDIENT_QUERY_CHARS} "
            "characters; use one ingredient name like rice."
        )
    if not (first_day and last_day):
        return invalid_request(MISSING_DATES_DETAIL)

    try:
        scope = restaurant_id(DATA_NAME)
        ingredient_id = _resolve_ingredient(query, scope, client)
        body = get_json(
            f"/restaurants/{scope}/ingredients/{ingredient_id}/inventory/waste",
            data_name=DATA_NAME,
            service=SERVICE,
            params={"start_date": first_day, "end_date": last_day},
            client=client,
            invalid_detail=INVALID_DATES_DETAIL,
            not_found=NOT_FOUND,
        )
    except BackendFailure as failure:
        return failure.result

    try:
        report = WasteReport.model_validate(body)
    except ValidationError as exc:
        logger.warning("Waste report response was malformed (%s)", type(exc).__name__)
        return unavailable(DATA_NAME, f"the {SERVICE} returned malformed data")

    requested = (scope, ingredient_id, first_day, last_day)
    returned = (report.restaurant_id, report.ingredient_id,
                report.start_date.isoformat(), report.end_date.isoformat())
    if returned != requested:
        logger.warning("Waste report response did not match the request")
        return unavailable(DATA_NAME, f"the {SERVICE} returned data for a different request")

    # Rebuilt from the wire form, so the result passes the same strict checks.
    result = IngredientWaste.model_validate({**report.model_dump(mode="json"), "summary": summarize(report)})
    return result.model_dump(mode="json")


@tool(parse_docstring=True)
def get_ingredient_waste(ingredient: str, first_day: str, last_day: str) -> dict:
    """Get how much of one ingredient was recorded as wasted (thrown away or spoiled) on specific calendar dates.

    Use this for waste questions, such as how much rice was wasted in January. For
    how much is in stock now, use get_stock_levels instead.

    Args:
        ingredient: One ingredient name, such as "rice".
        first_day: First day of the range, formatted YYYY-MM-DD.
        last_day: Last day of the range, formatted YYYY-MM-DD. This day is included; for a single day, use the same date as first_day.
    """
    return waste_report_for(ingredient, first_day, last_day)
