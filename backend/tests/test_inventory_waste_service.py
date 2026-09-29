"""Deterministic waste identity and safe pre-query guards."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.schemas import InventoryWasteRequest
from app.services.inventory_waste import (
    InventoryWasteError, waste_request_fingerprint, record_inventory_waste,
)


@pytest.fixture
def request_value():
    return InventoryWasteRequest(
        ingredient_id=1, idempotency_key=UUID("da399d94-bbe6-4534-b935-07b5c383dc07"),
        quantity="1.2500", unit="grams", reason="Counted waste",
    )


def test_fingerprint_normalizes_quantity_and_excludes_retry_key(request_value):
    other = request_value.model_copy(update={
        "quantity": Decimal("1.250000"), "idempotency_key": uuid4(),
    })
    digest = waste_request_fingerprint(1, 2, request_value)
    assert digest == waste_request_fingerprint(1, 2, other)
    assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)


@pytest.mark.parametrize("field,value", [
    ("ingredient_id", 2), ("quantity", Decimal("1.2501")),
    ("unit", "kilograms"), ("reason", "Counted waste "),
])
def test_fingerprint_binds_waste_content(request_value, field, value):
    assert waste_request_fingerprint(1, 2, request_value) != waste_request_fingerprint(
        1, 2, request_value.model_copy(update={field: value}),
    )


def test_fingerprint_binds_context(request_value):
    digest = waste_request_fingerprint(1, 2, request_value)
    assert digest != waste_request_fingerprint(2, 2, request_value)
    assert digest != waste_request_fingerprint(1, 3, request_value)


@pytest.mark.parametrize("value", [True, "1", 1.0, 0, -1, 2147483648, None])
@pytest.mark.parametrize("field", ["restaurant", "actor"])
def test_fingerprint_rejects_invalid_context_ids(request_value, value, field):
    with pytest.raises(ValidationError):
        waste_request_fingerprint(
            value if field == "restaurant" else 1, value if field == "actor" else 2, request_value,
        )


@pytest.mark.parametrize("value", [Decimal("-1"), Decimal("0"), Decimal("NaN"), 1.25])
def test_fingerprint_revalidates_bypassed_models(request_value, value):
    with pytest.raises(ValidationError):
        waste_request_fingerprint(1, 2, request_value.model_copy(update={"quantity": value}))


def test_non_postgres_session_is_rejected_without_connection(request_value):
    engine = create_engine("sqlite://")
    calls = []
    event.listen(engine, "connect", lambda *args: calls.append(True))
    try:
        with Session(engine) as session:
            with pytest.raises(InventoryWasteError, match="postgresql_required"):
                record_inventory_waste(session, 1, 2, request_value)
        assert calls == []
    finally:
        engine.dispose()


def test_waste_and_receipt_have_distinct_retry_fingerprints(request_value):
    from app.schemas.inventory_receipt import InventoryReceiptRequest
    from app.services.inventory_receipt import receipt_request_fingerprint
    receipt = InventoryReceiptRequest(**request_value.model_dump())
    assert waste_request_fingerprint(1, 2, request_value) != receipt_request_fingerprint(1, 2, receipt)
