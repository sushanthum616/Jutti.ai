"""What a model must return when it reads a supplier invoice photo.

Money and quantities are Decimal so the grader compares exact values, never
floats. Only what is printed on the invoice: matching lines to the restaurant's
ingredients and converting units happen later, in code.
"""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator


# Parsed as an exact Decimal, but shown to the model as a plain JSON number:
# Pydantic's default Decimal schema adds a regex that OpenAI rejects.
Amount = Annotated[Decimal, WithJsonSchema({"type": "number"})]


class InvoiceLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(description="Item description exactly as printed")
    quantity: Amount = Field(description="Quantity delivered (shipped), not quantity ordered")
    unit: str = Field(description="Unit as printed, e.g. kg, L, bag 10 kg, case (6 x 1 kg)")
    unit_price: Amount = Field(description="Price per unit, a number without the currency sign")
    line_total: Amount = Field(description="Line amount, a number without the currency sign")


class InvoiceExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier: str = Field(description="Supplier (seller) name")
    invoice_number: str
    invoice_date: str = Field(description="Invoice date as YYYY-MM-DD")
    lines: list[InvoiceLine] = Field(description="Product lines only; fees, discounts and taxes go in the totals")
    subtotal: Amount | None = None
    tax: Amount | None = None
    total: Amount = Field(description="Amount due")


# --- Agent API: POST /api/v1/agent/invoices/read and /apply --------------------
# Contract: docs/invoice-delivery-contract.md. Decimals go out as plain strings.

# Decoded image size limit, and the matching base64 length (4 chars per 3 bytes).
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BASE64_CHARS = (MAX_IMAGE_BYTES + 2) // 3 * 4
MAX_APPLY_LINES = 50
# The backend's Numeric(12,4) quantity limit.
MAX_GRAMS = Decimal("100000000")

PositiveLine = Annotated[int, Field(ge=1, le=500)]
PositiveId = Annotated[int, Field(gt=0, le=2147483647)]


class InvoiceReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image: str = Field(min_length=1, description="Base64 image bytes, no data-URL prefix")
    media_type: Literal["image/jpeg", "image/png"]


class ProposalInvoice(BaseModel):
    supplier: str
    invoice_number: str
    invoice_date: str
    subtotal: str | None
    tax: str | None
    total: str


class PriceCheck(BaseModel):
    """This line's price per kg against the ingredient's cost on file (agents/invoices/prices.py)."""

    invoice_per_kg: str
    on_file_per_kg: str
    change_percent: str  # signed, one decimal: "145.8", "-33.9", "0.0"
    direction: Literal["up", "down", "same"]
    alert: bool  # change of at least PRICE_ALERT_PERCENT either way
    text: str


class ProposalLine(BaseModel):
    line: int
    description: str
    quantity: str
    unit: str
    unit_price: str
    line_total: str
    match: Literal["matched", "suggested", "none"]
    ingredient_id: int | None
    ingredient_name: str | None
    grams: str | None
    conversion: str
    status: Literal["ready", "needs_quantity", "skip"]
    price: PriceCheck | None = None  # None: no cost on file, or the weight is unknown


class InvoiceProposal(BaseModel):
    proposal_id: str
    invoice: ProposalInvoice
    lines: list[ProposalLine]
    checks: list[str]
    summary: str
    model: str
    seconds: float


class ApplyLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line: PositiveLine
    ingredient_id: PositiveId
    grams: Annotated[Decimal, Field(gt=0, lt=MAX_GRAMS, decimal_places=4)]


class InvoiceApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: UUID
    supplier: Annotated[str, Field(min_length=1, max_length=200)]
    invoice_number: Annotated[str, Field(min_length=1, max_length=100)]
    lines: Annotated[list[ApplyLine], Field(min_length=1, max_length=MAX_APPLY_LINES)]

    @field_validator("lines")
    @classmethod
    def one_entry_per_line(cls, lines: list[ApplyLine]) -> list[ApplyLine]:
        numbers = [line.line for line in lines]
        if len(numbers) != len(set(numbers)):
            raise ValueError("each invoice line can be approved only once")
        return lines


class ApplyLineResult(BaseModel):
    line: int
    ingredient_name: str | None
    grams: str
    status: Literal["recorded", "already_recorded", "failed"]
    detail: str | None


class InvoiceApplyResponse(BaseModel):
    recorded: int
    already_recorded: int
    failed: int
    results: list[ApplyLineResult]
    summary: str
