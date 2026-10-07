from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas.inventory_threshold_configuration import (
    InventoryThresholdConfigurationRequest as Request,
    InventoryThresholdConfigurationResult as Result,
)

KEY = UUID("00000000-0000-4000-8000-000000000001")


def request(**changes):
    return Request(ingredient_id=3, idempotency_key=KEY,
                   threshold_quantity=changes.pop("threshold_quantity", Decimal("0")),
                   unit=changes.pop("unit", " kg "), **changes)


@pytest.mark.parametrize("value", [0, True, 1.5, "1e2", "-0", "+1", "01", "1.00000",
                                   " 1", "NaN", Decimal("NaN"), Decimal("Infinity"),
                                   Decimal("-1"), Decimal("100000000"), Decimal("0.00001")])
def test_rejects_unsafe_quantity(value):
    with pytest.raises(ValidationError):
        request(threshold_quantity=value)


@pytest.mark.parametrize("value", ["0", "99999999.9999", Decimal("1.23000"), Decimal("-0")])
def test_exact_quantities_and_serialization(value):
    result = request(threshold_quantity=value)
    assert result.model_dump(mode="json")["threshold_quantity"] == format(
        result.threshold_quantity if result.threshold_quantity else Decimal(0), ".4f",
    )


@pytest.mark.parametrize("value", [True, 0, -1, 2147483648, "3", 3.0])
def test_strict_ingredient_id(value):
    with pytest.raises(ValidationError):
        Request(ingredient_id=value, idempotency_key=KEY, threshold_quantity="0", unit="kg")


@pytest.mark.parametrize("value", [KEY.int, KEY.bytes, KEY.hex, "{" + str(KEY) + "}", "bad", None])
def test_explicit_uuid_only(value):
    with pytest.raises(ValidationError):
        Request(ingredient_id=1, idempotency_key=value, threshold_quantity="0", unit="kg")


@pytest.mark.parametrize("unit", ["", " \t", "x" * 51, 42])
def test_units_are_required_bounded_nonblank(unit):
    with pytest.raises(ValidationError):
        request(unit=unit)


def test_frozen_extra_forbidden_and_exact_unit():
    result = request()
    assert result.unit == " kg "
    with pytest.raises(ValidationError):
        result.unit = "g"
    with pytest.raises(ValidationError):
        request(extra="x")


def test_result_requires_complete_success_and_aware_timestamps():
    values = dict(request().model_dump(), command_id=1, event_id=2, threshold_id=3,
                  restaurant_id=1, recorded_by_user_id=2, outcome="created",
                  registered_at=datetime.now(timezone.utc), configured_at=datetime.now(timezone.utc))
    assert Result(**values).model_dump(mode="json")["threshold_quantity"] == "0.0000"
    with pytest.raises(ValidationError):
        Result(**{**values, "configured_at": datetime.now()})
    with pytest.raises(ValidationError):
        Result(**{**values, "configured_at": 123})
