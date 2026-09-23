from datetime import datetime, timedelta, timezone
import json

import pytest
from pydantic import ValidationError

from app.models import Order
from app.schemas import OrderRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "status": "open",
        "created_at": datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc),
        "completed_at": None,
        "recorded_by_user_id": None,
    }


def test_read_orm_without_database_preserves_record_and_normalizes_both_timestamps(payload):
    created = datetime(2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45)))
    completed = datetime(2026, 1, 15, 11, 0, 0, 123456, tzinfo=timezone(timedelta(hours=-8)))
    payload.update(status="completed", created_at=created, completed_at=completed, recorded_by_user_id=3)
    order = Order(**payload)
    before = {field: getattr(order, field) for field in payload}
    response = OrderRead.model_validate(order)
    assert json.loads(response.model_dump_json()) == {
        "id": 1,
        "restaurant_id": 2,
        "status": "completed",
        "created_at": "2026-01-15T18:30:00Z",
        "completed_at": "2026-01-15T19:00:00.123456Z",
        "recorded_by_user_id": 3,
    }
    assert response.created_at.tzinfo is timezone.utc
    assert response.completed_at.tzinfo is timezone.utc
    assert {field: getattr(order, field) for field in payload} == before
    assert order.created_at is created and order.completed_at is completed


@pytest.mark.parametrize("status", ["open", "completed", "cancelled"])
def test_saved_status_is_preserved_without_inventing_completion_time(payload, status):
    # The model does not enforce status/completion consistency; this read must not
    # silently repair a saved row or add a new lifecycle constraint.
    payload["status"] = status
    response = OrderRead(**payload)
    assert response.status == status
    assert response.model_dump(mode="json")["completed_at"] is None


@pytest.mark.parametrize("value", ["preparing", "Completed", "OPEN", "cancelled ", "", None, True, 1])
def test_unknown_or_coerced_status_is_rejected(payload, value):
    payload["status"] = value
    with pytest.raises(ValidationError) as error:
        OrderRead(**payload)
    assert error.value.errors()[0]["loc"] == ("status",)


@pytest.mark.parametrize("field", ["id", "restaurant_id", "recorded_by_user_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1"])
def test_ids_reject_out_of_range_or_coerced_values(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        OrderRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_maximum_postgresql_identifiers_are_valid(payload):
    payload.update(id=2147483647, restaurant_id=2147483647, recorded_by_user_id=2147483647)
    response = OrderRead(**payload)
    assert response.id == response.restaurant_id == response.recorded_by_user_id == 2147483647


@pytest.mark.parametrize("field", ["id", "restaurant_id", "created_at"])
def test_nonnullable_fields_reject_null(payload, field):
    payload[field] = None
    with pytest.raises(ValidationError) as error:
        OrderRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["created_at", "completed_at"])
@pytest.mark.parametrize("value", [datetime(2026, 1, 15), "2026-01-15T18:30:00"])
def test_timestamps_reject_naive_values(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        OrderRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_null_completion_and_recorder_remain_explicit_in_json(payload):
    response = OrderRead(**payload).model_dump(mode="json")
    assert response["completed_at"] is None
    assert response["recorded_by_user_id"] is None
    assert set(response) == set(payload)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "status", "created_at", "completed_at", "recorded_by_user_id",
])
def test_saved_response_requires_all_fields_even_when_nullable(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        OrderRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize(("field", "value"), [
    ("total", "12.50"), ("channel", "Dine-in"), ("items", []), ("placed_at", "2026-01-15T18:30:00Z"),
])
def test_demo_only_fields_are_not_silently_accepted(payload, field, value):
    with pytest.raises(ValidationError) as error:
        OrderRead(**payload, **{field: value})
    assert error.value.errors()[0]["loc"] == (field,)
    assert error.value.errors()[0]["type"] == "extra_forbidden"


@pytest.mark.parametrize("completed", [False, True])
def test_json_round_trip_preserves_nullable_and_completed_records(payload, completed):
    if completed:
        payload.update(status="completed", completed_at=datetime(2026, 1, 15, 19, 0, tzinfo=timezone.utc), recorded_by_user_id=3)
    response = OrderRead(**payload)
    restored = OrderRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert restored.created_at.tzinfo is timezone.utc


def test_serialization_schema_describes_canonical_backend_contract():
    schema = OrderRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "status", "created_at", "completed_at", "recorded_by_user_id",
    }
    assert schema["additionalProperties"] is False
    properties = schema["properties"]
    assert properties["status"]["enum"] == ["open", "completed", "cancelled"]
    assert properties["created_at"]["format"] == "date-time"
    assert {option["type"] for option in properties["completed_at"]["anyOf"]} == {"string", "null"}
    assert next(option for option in properties["completed_at"]["anyOf"] if option["type"] == "string")["format"] == "date-time"
    for field in ["id", "restaurant_id"]:
        assert properties[field]["type"] == "integer"
        assert properties[field]["exclusiveMinimum"] == 0
        assert properties[field]["maximum"] == 2147483647
    recorder = properties["recorded_by_user_id"]["anyOf"]
    assert {option["type"] for option in recorder} == {"integer", "null"}
    integer = next(option for option in recorder if option["type"] == "integer")
    assert integer["exclusiveMinimum"] == 0
    assert integer["maximum"] == 2147483647
