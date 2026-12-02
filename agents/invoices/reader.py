"""Read a supplier invoice image with a vision model.

The model only copies what is printed into InvoiceExtraction (JSON-schema
constrained). Everything after that (checks, matching, grams) is code. The
invoice eval (agents/evals/invoice_eval.py) calls this same function, so the
measured accuracy is the product's accuracy.
"""

import base64

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ..schemas.invoice import InvoiceExtraction

SYSTEM_PROMPT = """You read photos of supplier invoices for a restaurant. Copy what is printed; never guess.
- lines: one entry per product line, in printed order. Delivery charges, discounts and taxes are not lines.
- quantity: the quantity delivered or shipped, not the quantity ordered.
- unit: as printed (for example kg, lb, case, bag 10 kg); "" if no unit is printed.
- unit_price, line_total, subtotal, tax, total: plain numbers, no $ sign or commas.
- invoice_date: YYYY-MM-DD.
- subtotal, tax: null if not printed."""


class InvoiceReadError(Exception):
    """The model answered, but not with a usable invoice reading."""


def image_message(data: bytes, media_type: str) -> HumanMessage:
    encoded = base64.b64encode(data).decode("ascii")
    return HumanMessage(
        content=[
            {"type": "text", "text": "Read this invoice."},
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}},
        ]
    )


def read_invoice(model: BaseChatModel, data: bytes, media_type: str) -> InvoiceExtraction:
    """The model's reading. Raises InvoiceReadError for an unusable answer; a
    model or connection failure propagates as its own exception."""
    structured = model.with_structured_output(InvoiceExtraction, method="json_schema", include_raw=True)
    result = structured.invoke([SystemMessage(SYSTEM_PROMPT), image_message(data, media_type)])
    parsed = result.get("parsed") if isinstance(result, dict) else None
    if result.get("parsing_error") is not None or not isinstance(parsed, InvoiceExtraction):
        raise InvoiceReadError("the model's answer was not a valid invoice reading")
    if not parsed.lines:
        raise InvoiceReadError("no product lines were found")
    return parsed
