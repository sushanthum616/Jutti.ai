"""Update representations only; no update execution or database access."""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import InventoryThresholdUpdateRequest, InventoryThresholdUpdateResult
from app.services.inventory_threshold_configuration import threshold_update_request_fingerprint

KEY = UUID("00000000-0000-4000-8000-000000000001")
NOW = datetime(2026, 10, 9, tzinfo=timezone.utc)


def values(**changes):
    return dict(ingredient_id=3, idempotency_key=KEY, threshold_quantity=Decimal("10"),
                unit="grams", expected_threshold_id=4, expected_revision=1) | changes


@pytest.mark.parametrize("field", ["ingredient_id", "expected_threshold_id", "expected_revision"])
@pytest.mark.parametrize("bad", [True, 0, -1, "1", 1.0, 2147483648, None])
def test_identifiers_and_revision_are_strict_bounded(field, bad):
    with pytest.raises(ValidationError):
        InventoryThresholdUpdateRequest(**values(**{field: bad}))


@pytest.mark.parametrize("quantity", [Decimal("0"), Decimal("-0"),
    Decimal("10.00000"), Decimal("99999999.9999"), "10.0000"])
def test_existing_exact_quantity_parser_is_reused(quantity):
    request = InventoryThresholdUpdateRequest(**values(threshold_quantity=quantity))
    assert request.model_dump(mode="json")["threshold_quantity"] == format(
        Decimal(quantity) if Decimal(quantity) != 0 else Decimal(0), ".4f")


@pytest.mark.parametrize("quantity", [10, 10.0, True, Decimal("NaN"),
    Decimal("Infinity"), Decimal("-1"), Decimal("0.00001"), Decimal("100000000"),
    "1e1", "10.00000"])
def test_invalid_or_inexact_quantity_rejected(quantity):
    with pytest.raises(ValidationError):
        InventoryThresholdUpdateRequest(**values(threshold_quantity=quantity))


@pytest.mark.parametrize("unit", ["", " ", "x" * 51, 10, None])
def test_unit_remains_exact_bounded_nonblank(unit):
    with pytest.raises(ValidationError):
        InventoryThresholdUpdateRequest(**values(unit=unit))


def test_request_is_frozen_and_rejects_client_authority_fields():
    with pytest.raises(ValidationError):
        InventoryThresholdUpdateRequest(**values(role="owner"))
    request = InventoryThresholdUpdateRequest(**values(unit=" grams "))
    assert request.unit == " grams "
    with pytest.raises(ValidationError):
        request.expected_revision = 2


@pytest.mark.parametrize("change", [
    {"ingredient_id": 5}, {"expected_threshold_id": 5}, {"expected_revision": 2},
    {"threshold_quantity": Decimal("11")}, {"unit": "Grams"},
])
def test_fingerprint_binds_all_reviewed_input(change):
    original = threshold_update_request_fingerprint(1, 2, InventoryThresholdUpdateRequest(**values()))
    assert original != threshold_update_request_fingerprint(1, 2, InventoryThresholdUpdateRequest(**values(**change)))


def test_fingerprint_binds_actor_scope_but_excludes_lookup_key():
    request = InventoryThresholdUpdateRequest(**values())
    original = threshold_update_request_fingerprint(1, 2, request)
    assert original != threshold_update_request_fingerprint(2, 2, request)
    assert original != threshold_update_request_fingerprint(1, 5, request)
    equivalent = InventoryThresholdUpdateRequest(**values(threshold_quantity=Decimal("10.00000"), idempotency_key=UUID(int=1)))
    with localcontext() as ctx:
        ctx.prec = 2
        assert original == threshold_update_request_fingerprint(1, 2, equivalent)


@pytest.mark.parametrize("change", [{"expected_revision": True}, {"unexpected": 1},
    {"threshold_quantity": Decimal("0.00001")}])
def test_fingerprint_revalidates_bypassed_objects(change):
    request = InventoryThresholdUpdateRequest(**values()).model_copy(update=change)
    with pytest.raises((ValidationError, ValueError)):
        threshold_update_request_fingerprint(1, 2, request)


def result(**changes):
    return InventoryThresholdUpdateResult(**(
        values() | dict(command_id=5, event_id=6, threshold_id=4, restaurant_id=1,
            recorded_by_user_id=2, previous_quantity=Decimal("9"),
            previous_revision=1, new_revision=2, outcome="updated",
            registered_at=NOW, configured_at=NOW) | changes))


def test_result_retains_exact_original_snapshots_and_utc():
    saved = result()
    wire = saved.model_dump(mode="json")
    assert wire["previous_quantity"] == "9.0000" and wire["threshold_quantity"] == "10.0000"
    assert wire["registered_at"].endswith("Z") and wire["configured_at"].endswith("Z")


@pytest.mark.parametrize("change", [
    {"threshold_id": 5}, {"previous_revision": 2}, {"new_revision": 3},
    {"previous_quantity": Decimal("10")}, {"outcome": "created"},
    {"outcome": "unchanged"}, {"registered_at": datetime(2026, 10, 9)},
])
def test_result_rejects_inconsistent_original_evidence(change):
    with pytest.raises(ValidationError):
        result(**change)


def test_unchanged_at_maximum_revision_requires_no_increment():
    saved = result(expected_revision=2147483647, previous_revision=2147483647,
        new_revision=2147483647, previous_quantity=Decimal("10"), outcome="unchanged")
    assert saved.new_revision == 2147483647
    with pytest.raises(ValidationError):
        result(expected_revision=2147483647, previous_revision=2147483647, new_revision=2147483648)
