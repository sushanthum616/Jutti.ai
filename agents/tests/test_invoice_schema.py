"""The schema the vision model is constrained to works for Ollama and OpenAI."""

import json
from decimal import Decimal

from agents.schemas.invoice import InvoiceExtraction


def test_amounts_are_plain_json_numbers_with_no_regex():
    # OpenAI's structured output rejects regex lookaround, which Pydantic's
    # default Decimal schema uses.
    schema = json.dumps(InvoiceExtraction.model_json_schema())
    assert "pattern" not in schema
    line = InvoiceExtraction.model_json_schema()["$defs"]["InvoiceLine"]["properties"]
    assert line["quantity"]["type"] == "number"


def test_readings_still_parse_to_exact_decimals():
    reading = InvoiceExtraction.model_validate_json(
        '{"supplier": "S", "invoice_number": "1", "invoice_date": "2026-11-24",'
        ' "lines": [{"description": "Rice", "quantity": 3, "unit": "bag 10 kg",'
        ' "unit_price": 18.5, "line_total": "55.50"}], "subtotal": null, "tax": null, "total": 0.1}'
    )
    assert reading.lines[0].unit_price == Decimal("18.5")
    assert reading.lines[0].line_total == Decimal("55.50")
    assert reading.total == Decimal("0.1")  # not 0.1000000000000000055…
