from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from app.models import Expense
from app.schemas import ExpenseRead


@pytest.fixture
def payload():
    return {
        "id": 1,
        "restaurant_id": 2,
        "category": "Utilities",
        "amount": Decimal("125.50"),
        "incurred_on": date(2026, 1, 16),
        "description": "Electricity bill",
        "recorded_by_user_id": None,
        "created_at": datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc),
    }


def test_read_orm_without_database_preserves_values_and_normalizes_timestamp(payload):
    local_stamp = datetime(
        2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45))
    )
    payload.update(created_at=local_stamp, category="  Utilities  ", description=" Café bill ")
    expense = Expense(**payload)
    before = {field: getattr(expense, field) for field in payload}
    response = ExpenseRead.model_validate(expense)
    assert json.loads(response.model_dump_json()) == {
        **payload,
        "amount": "125.50",
        "incurred_on": "2026-01-16",
        "created_at": "2026-01-15T18:30:00Z",
    }
    assert response.created_at.tzinfo is timezone.utc
    assert response.incurred_on == date(2026, 1, 16)
    assert {field: getattr(expense, field) for field in payload} == before
    assert expense.created_at is local_stamp
    assert expense.amount is payload["amount"]


@pytest.mark.parametrize(("amount", "expected"), [
    ("0.01", "0.01"), ("12.3", "12.30"), ("1.2300", "1.23"),
    ("9999999999.99", "9999999999.99"),
])
def test_amount_preserves_decimal_and_serializes_two_places(payload, amount, expected):
    payload["amount"] = Decimal(amount)
    response = ExpenseRead(**payload)
    assert isinstance(response.model_dump()["amount"], Decimal)
    assert response.model_dump()["amount"] == Decimal(amount)
    assert response.model_dump(mode="json")["amount"] == expected
    assert json.loads(response.model_dump_json())["amount"] == expected


@pytest.mark.parametrize("amount", [
    Decimal("0"), Decimal("-0.00"), Decimal("-0.01"),
    Decimal("10000000000"), Decimal("0.001"), Decimal("9999999999.999"),
    Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity"),
    None, True, 1, 1.25, "1.25",
])
def test_amount_rejects_invalid_or_non_decimal_python_values(payload, amount):
    payload["amount"] = amount
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload)
    assert error.value.errors()[0]["loc"] == ("amount",)


@pytest.mark.parametrize("field", ["id", "restaurant_id", "recorded_by_user_id"])
@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.5, "1"])
def test_ids_require_positive_postgresql_integers(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["id", "restaurant_id"])
def test_required_ids_reject_null(payload, field):
    payload[field] = None
    with pytest.raises(ValidationError):
        ExpenseRead(**payload)


def test_ids_accept_maximum_postgresql_integer(payload):
    payload.update(id=2147483647, restaurant_id=2147483647, recorded_by_user_id=2147483647)
    response = ExpenseRead(**payload)
    assert response.id == response.restaurant_id == response.recorded_by_user_id == 2147483647


@pytest.mark.parametrize("recorder", [None, 3])
def test_nullable_recorder_is_preserved(payload, recorder):
    payload["recorded_by_user_id"] = recorder
    assert ExpenseRead(**payload).model_dump(mode="json")["recorded_by_user_id"] == recorder


@pytest.mark.parametrize(("field", "value"), [
    ("category", "é" * 100), ("description", "é" * 500),
    ("category", "  Rent  "), ("description", " bill "),
    ("category", ""), ("description", ""),
])
def test_stored_text_is_preserved_without_new_nonblank_constraints(payload, field, value):
    payload[field] = value
    assert getattr(ExpenseRead(**payload), field) == value


@pytest.mark.parametrize(("field", "value"), [
    ("category", "x" * 101), ("description", "x" * 501),
])
def test_overlong_text_is_rejected(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["category", "description"])
@pytest.mark.parametrize("value", [None, 123, True, b"bill"])
def test_text_rejects_non_strings(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError):
        ExpenseRead(**payload)


@pytest.mark.parametrize("value", [
    None, "2026-01-16", 1768521600, True,
    datetime(2026, 1, 16), datetime(2026, 1, 16, tzinfo=timezone.utc),
])
def test_incurred_on_requires_a_date_not_a_timestamp_in_python(payload, value):
    payload["incurred_on"] = value
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload)
    assert error.value.errors()[0]["loc"] == ("incurred_on",)


@pytest.mark.parametrize("value", [None, datetime(2026, 1, 15), "2026-01-15T18:30:00"])
def test_created_at_rejects_null_and_naive_timestamps(payload, value):
    payload["created_at"] = value
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload)
    assert error.value.errors()[0]["loc"] == ("created_at",)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "category", "amount", "incurred_on",
    "description", "recorded_by_user_id", "created_at",
])
def test_all_saved_fields_are_required_including_nullable_recorder(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


def test_extra_fields_rejected(payload):
    with pytest.raises(ValidationError) as error:
        ExpenseRead(**payload, inventory_id=3)
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_json_round_trip_preserves_amount_date_and_timestamp(payload):
    response = ExpenseRead(**payload)
    restored = ExpenseRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert isinstance(restored.amount, Decimal)
    assert type(restored.incurred_on) is date
    assert restored.created_at.tzinfo is timezone.utc


def test_serialization_schema_matches_response_contract():
    schema = ExpenseRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == {
        "id", "restaurant_id", "category", "amount", "incurred_on",
        "description", "recorded_by_user_id", "created_at",
    }
    assert schema["additionalProperties"] is False
    properties = schema["properties"]
    assert properties["amount"]["type"] == "string"
    assert properties["incurred_on"]["format"] == "date"
    assert properties["created_at"]["format"] == "date-time"
    assert properties["category"]["maxLength"] == 100
    assert properties["description"]["maxLength"] == 500
    for field in ["id", "restaurant_id"]:
        assert properties[field]["type"] == "integer"
        assert properties[field]["exclusiveMinimum"] == 0
        assert properties[field]["maximum"] == 2147483647
    recorder = properties["recorded_by_user_id"]["anyOf"]
    assert {item["type"] for item in recorder} == {"integer", "null"}
    integer = next(item for item in recorder if item["type"] == "integer")
    assert integer["exclusiveMinimum"] == 0
    assert integer["maximum"] == 2147483647
