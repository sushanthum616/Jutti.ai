"""Reversal identity and pre-query guards, without database access."""

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.schemas import InventoryReversalRequest
from app.services.inventory_reversal import (
    InventoryReversalError, record_inventory_reversal, reversal_request_fingerprint,
)


@pytest.fixture
def request_value():
    return InventoryReversalRequest(
        original_operation_id=1, idempotency_key=uuid4(), reason="Reviewed correction",
    )


def test_fingerprint_normalizes_uuid_and_excludes_key(request_value):
    first = reversal_request_fingerprint(1, 2, request_value)
    other = request_value.model_copy(update={"idempotency_key": str(uuid4()).upper()})
    assert first == reversal_request_fingerprint(1, 2, other)
    assert len(first) == 64 and all(c in "0123456789abcdef" for c in first)


@pytest.mark.parametrize("field,value", [
    ("original_operation_id", 2), ("reason", "Reviewed correction "),
])
def test_changed_content_changes_fingerprint(request_value, field, value):
    assert reversal_request_fingerprint(1, 2, request_value) != reversal_request_fingerprint(
        1, 2, request_value.model_copy(update={field: value}),
    )


def test_fingerprint_binds_context(request_value):
    original = reversal_request_fingerprint(1, 2, request_value)
    assert original != reversal_request_fingerprint(2, 2, request_value)
    assert original != reversal_request_fingerprint(1, 3, request_value)


@pytest.mark.parametrize("value", [True, "1", 1.0, 0, -1, 2147483648, None])
@pytest.mark.parametrize("field", ["restaurant", "actor", "original"])
def test_invalid_context_and_bypassed_request_rejected(request_value, value, field):
    request = request_value.model_copy(update={"original_operation_id": value}) if field == "original" else request_value
    with pytest.raises(ValidationError):
        reversal_request_fingerprint(value if field == "restaurant" else 1,
                                     value if field == "actor" else 2, request)


def test_non_postgres_session_rejected_without_connection(request_value):
    engine = create_engine("sqlite://")
    calls = []
    event.listen(engine, "connect", lambda *args: calls.append(True))
    try:
        with Session(engine) as session:
            with pytest.raises(InventoryReversalError, match="postgresql_required"):
                record_inventory_reversal(session, 1, 2, request_value)
        assert calls == []
    finally:
        engine.dispose()
