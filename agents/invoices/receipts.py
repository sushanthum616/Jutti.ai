"""Add the manager's approved invoice lines to stock, one backend receipt per line.

The only write in the agent layer, and it runs only from /invoices/apply, which
the frontend calls when the manager presses Approve. The model is not involved.

Safety:
- Each line's idempotency key comes from the invoice itself (supplier, invoice
  number, line, ingredient), not from one reading of it. Pressing Approve twice,
  retrying after a timeout, or photographing the same invoice again all send the
  same keys, so a delivery is added once. The backend replays a repeated key
  (reported here as "already added") and refuses one with different grams.
- The reason is built from the same normalized text as the key, because the
  backend fingerprints it: a re-read that only differs in casing or spacing must
  replay, not be refused.
  Known limit: if a re-read numbers the lines differently, the keys differ.
- The ingredient must belong to the configured restaurant and be stocked in
  grams; the backend checks again inside its own transaction.
- Lines are independent receipts: one can fail while others succeed, and the
  result says which.
"""

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
from pydantic import TypeAdapter, ValidationError

from ..schemas.inventory import Ingredient, plain_decimal
from ..schemas.invoice import ApplyLineResult, InvoiceApplyRequest, InvoiceApplyResponse
from ..tools.backend import BackendFailure, send
from .proposal import STOCK_UNIT

logger = logging.getLogger(__name__)

DATA_NAME = "Stock receipts"
SERVICE = "inventory service"
# Fixed namespace so the same approval always produces the same keys.
RECEIPT_KEY_NAMESPACE = uuid.UUID("6c0f4f0e-3c55-4b47-9b8e-5e1d2f9a7c31")
MAX_REASON_CHARS = 500
FOUR_PLACES = Decimal("0.0001")
# The backend's own "replayed" flag decides when present. Without it (an older
# backend), a receipt created before this request started, allowing for clock
# jitter, is taken as a replay of an earlier approval.
REPLAY_TOLERANCE = timedelta(seconds=1)
ALREADY_ADDED = "Already added from this invoice earlier, so not added again."
_DATETIME = TypeAdapter(datetime)

CODE_DETAILS = {
    "stock_not_initialized": "Stock for this ingredient hasn't been opened, so a delivery can't be added.",
    "unknown_stock": "Stock for this ingredient hasn't been opened, so a delivery can't be added.",
    "unit_mismatch": "This ingredient's stock unit doesn't match; check the ingredient and try again.",
    "idempotency_conflict": (
        "This invoice line was already added to stock with a different quantity, so nothing was added. "
        "Check this ingredient's stock."
    ),
    "balance_out_of_range": "The new stock balance would be too large to record.",
    "reconciliation_failed": "This ingredient's stock records don't add up; they need checking first.",
    "receipt_history_inconsistent": "This ingredient's stock records don't add up; they need checking first.",
    "stock_ownership_inconsistent": "This ingredient's stock records don't add up; they need checking first.",
    "actor_not_eligible": "No manager on file is allowed to record deliveries.",
}


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def receipt_key(supplier: str, invoice_number: str, line: int, ingredient_id: int) -> uuid.UUID:
    """The same invoice line always gets the same key, however often it's read or approved."""
    name = json.dumps([_normalized(supplier), _normalized(invoice_number), line, ingredient_id])
    return uuid.uuid5(RECEIPT_KEY_NAMESPACE, name)


def receipt_reason(supplier: str, invoice_number: str) -> str:
    """Readable, and identical for every reading that gets the same key."""
    invoice, seller = _normalized(invoice_number).upper(), _normalized(supplier).title()
    reason = f"Invoice {invoice} from {seller} (read by the assistant, approved by the manager)"
    return reason[:MAX_REASON_CHARS]


def _refusal(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if response.status_code == 404:
        # Only the backend's exact text means the ingredient; any other 404 (a
        # missing route, a proxy) says nothing about it.
        if detail == "Ingredient not found.":
            return "This ingredient wasn't found in the restaurant."
        return "The inventory service can't record deliveries (HTTP 404)."
    if response.status_code == 409:
        code = detail.get("code") if isinstance(detail, dict) else None
        return CODE_DETAILS.get(code, "The inventory service refused this delivery.")
    if response.status_code == 422:
        return "The inventory service rejected the quantity or ingredient."
    return f"The inventory service returned HTTP {response.status_code}."


def _is_replay(result: dict, started: datetime) -> bool:
    replayed = result.get("replayed")
    if isinstance(replayed, bool):
        return replayed
    return _created_before(result.get("created_at"), started)


def _created_before(created_at: object, started: datetime) -> bool:
    try:
        created = _DATETIME.validate_python(created_at)
    except ValidationError:
        return False
    return created.tzinfo is not None and created < started - REPLAY_TOLERANCE


def _record(scope: int, body: dict, ingredient_id: int, client: httpx.Client | None) -> tuple[str, str | None]:
    """("recorded", None), ("already_recorded", why) or ("failed", why)."""
    started = datetime.now(timezone.utc)
    response = send(
        "POST", f"/restaurants/{scope}/ingredients/{ingredient_id}/inventory/receipts", body,
        data_name=DATA_NAME, service=SERVICE, client=client,
    )
    if response.status_code not in (200, 201):
        logger.warning("Stock receipt refused with HTTP %s", response.status_code)
        return "failed", _refusal(response)
    try:
        result = response.json()
        confirmed = (
            result["ingredient_id"] == ingredient_id
            and Decimal(str(result["quantity_received"])) == Decimal(body["quantity"])
        )
    except (ValueError, KeyError, TypeError, ArithmeticError):
        confirmed = False
    if not confirmed:
        logger.warning("Stock receipt response did not match the request")
        return "failed", "The inventory service's answer didn't match this delivery; check the stock before retrying."
    if _is_replay(result, started):
        return "already_recorded", ALREADY_ADDED
    return "recorded", None


def apply_lines(
    request: InvoiceApplyRequest, scope: int, ingredients: list[Ingredient], client: httpx.Client | None = None
) -> InvoiceApplyResponse:
    by_id = {ingredient.id: ingredient for ingredient in ingredients if ingredient.restaurant_id == scope}
    reason = receipt_reason(request.supplier, request.invoice_number)
    results = []
    for line in request.lines:
        ingredient = by_id.get(line.ingredient_id)
        grams = line.grams.quantize(FOUR_PLACES)
        status = "failed"
        if ingredient is None:
            detail = "This isn't one of the restaurant's ingredients."
        elif ingredient.unit != STOCK_UNIT:
            detail = f"{ingredient.name} is stocked in {ingredient.unit}, not grams."
        else:
            key = receipt_key(request.supplier, request.invoice_number, line.line, ingredient.id)
            body = {
                "idempotency_key": str(key),
                "quantity": f"{grams:f}",
                "unit": STOCK_UNIT,
                "reason": reason,
            }
            try:
                status, detail = _record(scope, body, ingredient.id, client)
            except BackendFailure as failure:
                detail = failure.result["detail"]
        results.append(ApplyLineResult(
            line=line.line,
            ingredient_name=ingredient.name if ingredient else None,
            grams=plain_decimal(grams),
            status=status,
            detail=detail,
        ))
    return _response(results)


def _names(results: list[ApplyLineResult]) -> str:
    return ", ".join(r.ingredient_name or f"line {r.line}" for r in results)


def _response(results: list[ApplyLineResult]) -> InvoiceApplyResponse:
    recorded = [r for r in results if r.status == "recorded"]
    already = [r for r in results if r.status == "already_recorded"]
    failed = [r for r in results if r.status == "failed"]
    summary = f"Added {len(recorded)} of {len(results)} line{'s' if len(results) != 1 else ''} to stock."
    if already:
        were = "was" if len(already) == 1 else "were"
        summary += f" {len(already)} {were} already added from this invoice earlier: {_names(already)}."
    if failed:
        summary += f" {len(failed)} failed: {_names(failed)}."
    return InvoiceApplyResponse(
        recorded=len(recorded), already_recorded=len(already), failed=len(failed), results=results, summary=summary
    )
