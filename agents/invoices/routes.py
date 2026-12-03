"""Invoice endpoints (docs/invoice-delivery-contract.md).

POST /api/v1/agent/invoices/read    photo -> proposal; nothing is saved
POST /api/v1/agent/invoices/apply   the manager's approved lines -> stock receipts

Both are sync endpoints (FastAPI runs them in a worker thread) because the model
and backend calls block. Reading shares the chat's query slots: a local model
does one thing at a time. Invoice contents are never logged.
"""

import base64
import binascii
import logging
import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from ..schemas.invoice import (
    MAX_IMAGE_BASE64_CHARS,
    MAX_IMAGE_BYTES,
    InvoiceApplyRequest,
    InvoiceApplyResponse,
    InvoiceProposal,
    InvoiceReadRequest,
)
from ..tools.backend import BackendFailure, restaurant_id
from ..tools.inventory_tools import fetch_ingredients
from ..tools.periods import restaurant_today
from .matching import suggest_ingredients
from .proposal import build_proposal
from .reader import InvoiceReadError, read_invoice
from .receipts import apply_lines

logger = logging.getLogger(__name__)

READ_PATH = "/api/v1/agent/invoices/read"
APPLY_PATH = "/api/v1/agent/invoices/apply"
DATA_NAME = "Inventory data"
SIGNATURES = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}
TOO_LARGE = f"The photo is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB."
UNREADABLE = "I couldn't read an invoice in that photo. Try a sharp, flat, well-lit photo of the whole page."
UNAVAILABLE = "Invoice reading is unavailable right now. Please try again."
BUSY = "The assistant is busy with other questions. Please try again in a moment."

router = APIRouter()


def decoded_image(body: InvoiceReadRequest) -> bytes:
    """The image bytes, checked for size and type before any model sees them."""
    if len(body.image) > MAX_IMAGE_BASE64_CHARS:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    try:
        data = base64.b64decode(body.image, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="The image isn't valid base64.") from None
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    if not data.startswith(SIGNATURES[body.media_type]):
        kind = "PNG" if body.media_type == "image/png" else "JPEG"
        raise HTTPException(status_code=422, detail=f"The file isn't a {kind} image.")
    return data


def _ingredients(request: Request) -> tuple[int, list]:
    try:
        scope = restaurant_id(DATA_NAME)
        return scope, fetch_ingredients(scope, request.app.state.http_client)
    except BackendFailure as failure:
        raise HTTPException(status_code=503, detail=failure.result["detail"]) from None


@router.post(READ_PATH, response_model=InvoiceProposal)
def read(body: InvoiceReadRequest, request: Request) -> InvoiceProposal:
    data = decoded_image(body)
    slots = request.app.state.query_slots
    if not slots.acquire(blocking=False):
        raise HTTPException(status_code=429, detail=BUSY)
    proposal_id = str(uuid4())
    started = time.perf_counter()
    try:
        _, ingredients = _ingredients(request)
        model = request.app.state.vision_model
        try:
            reading = read_invoice(model, data, body.media_type)
        except InvoiceReadError as exc:
            logger.warning("Invoice %s unreadable (%s)", proposal_id, exc)
            raise HTTPException(status_code=422, detail=UNREADABLE) from None
        except Exception as exc:  # model or connection failure; never leak internals
            logger.error("Invoice %s read failed (%s)", proposal_id, type(exc).__name__)
            raise HTTPException(status_code=503, detail=UNAVAILABLE) from None
        proposal = build_proposal(
            reading,
            ingredients,
            lambda lines: suggest_ingredients(model, lines, ingredients),
            proposal_id=proposal_id,
            model_name=str(getattr(model, "model", "unknown")),
            seconds=time.perf_counter() - started,
            today=restaurant_today(),
        )
    finally:
        slots.release()
    logger.info(
        "Invoice %s read in %.2fs: %d lines, %d ready, %d checks",
        proposal_id, proposal.seconds, len(proposal.lines),
        sum(line.status == "ready" for line in proposal.lines), len(proposal.checks),
    )
    return proposal


@router.post(APPLY_PATH, response_model=InvoiceApplyResponse)
def apply(body: InvoiceApplyRequest, request: Request) -> InvoiceApplyResponse:
    scope, ingredients = _ingredients(request)
    response = apply_lines(body, scope, ingredients, request.app.state.http_client)
    logger.info(
        "Invoice %s applied: %d recorded, %d already recorded, %d failed",
        body.proposal_id, response.recorded, response.already_recorded, response.failed
    )
    return response
