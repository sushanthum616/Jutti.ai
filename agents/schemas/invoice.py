"""What a model must return when it reads a supplier invoice photo.

Money and quantities are Decimal so the grader compares exact values, never
floats. Only what is printed on the invoice: matching lines to the restaurant's
ingredients and converting units happen later, in code.
"""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class InvoiceLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(description="Item description exactly as printed")
    quantity: Decimal = Field(description="Quantity delivered (shipped), not quantity ordered")
    unit: str = Field(description="Unit as printed, e.g. kg, L, bag 10 kg, case (6 x 1 kg)")
    unit_price: Decimal = Field(description="Price per unit, a number without the currency sign")
    line_total: Decimal = Field(description="Line amount, a number without the currency sign")


class InvoiceExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier: str = Field(description="Supplier (seller) name")
    invoice_number: str
    invoice_date: str = Field(description="Invoice date as YYYY-MM-DD")
    lines: list[InvoiceLine] = Field(description="Product lines only; fees, discounts and taxes go in the totals")
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal = Field(description="Amount due")
