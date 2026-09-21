from datetime import datetime, timedelta, timezone
import json

import pytest
from pydantic import ValidationError

from app.models import Restaurant
from app.schemas import RestaurantCreate, RestaurantRead, RestaurantUpdate


@pytest.fixture
def payload():
    return {
        "name": "RestroPilot Demo",
        "currency": "USD",
        "timezone": "America/Los_Angeles",
    }


def test_create_trims_surrounding_whitespace(payload):
    request = RestaurantCreate.model_validate(
        {field: f"  {value}  " for field, value in payload.items()}
    )
    assert request.model_dump() == payload


def test_name_length_boundary_and_unicode(payload):
    payload["name"] = "é" * 150
    assert RestaurantCreate(**payload).name == payload["name"]


@pytest.mark.parametrize("field", ["name", "currency", "timezone"])
def test_create_requires_each_field(payload, field):
    del payload[field]
    with pytest.raises(ValidationError) as error:
        RestaurantCreate(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["name", "currency", "timezone"])
@pytest.mark.parametrize("value", [None, 123, True, b"USD"])
def test_create_requires_strings(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        RestaurantCreate(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", " \t\n "),
        ("name", "x" * 151),
        ("currency", "US"),
        ("currency", "USDD"),
        ("currency", "usd"),
        ("currency", "U1D"),
        ("currency", "ÜSD"),
        ("timezone", ""),
        ("timezone", "Not/A_Timezone"),
        ("timezone", "../UTC"),
        ("timezone", "/UTC"),
        ("timezone", "x" * 65),
    ],
)
def test_create_rejects_invalid_values(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        RestaurantCreate(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("zone", ["UTC", "America/Los_Angeles", "Asia/Kathmandu"])
def test_create_accepts_recognized_timezones(payload, zone):
    payload["timezone"] = zone
    assert RestaurantCreate(**payload).timezone == zone


def test_currency_validation_checks_format_not_registry_membership(payload):
    payload["currency"] = "ZZZ"
    assert RestaurantCreate(**payload).currency == "ZZZ"


@pytest.mark.parametrize(
    ("field", "value"),
    [("id", 99), ("created_at", "2026-01-15T18:00:00Z"), ("unexpected", "value")],
)
def test_create_rejects_server_managed_and_unknown_fields(payload, field, value):
    with pytest.raises(ValidationError) as error:
        RestaurantCreate(**payload, **{field: value})
    assert error.value.errors()[0]["loc"] == (field,)
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_read_serializes_orm_attributes_to_utc_json_without_database(payload):
    local_stamp = datetime(
        2026, 1, 16, 0, 15, tzinfo=timezone(timedelta(hours=5, minutes=45))
    )
    # Populate generated fields as a persisted record would; no session is used.
    restaurant = Restaurant(id=7, created_at=local_stamp, **payload)
    response = RestaurantRead.model_validate(restaurant)
    assert response.created_at == datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc)
    assert response.created_at.tzinfo is timezone.utc
    assert json.loads(response.model_dump_json()) == {
        **payload,
        "id": 7,
        "created_at": "2026-01-15T18:30:00Z",
    }
    assert restaurant.created_at is local_stamp


@pytest.mark.parametrize("created_at", [None, datetime(2026, 1, 15, 18, 30)])
def test_read_rejects_missing_or_naive_timestamp(payload, created_at):
    with pytest.raises(ValidationError) as error:
        RestaurantRead(id=1, created_at=created_at, **payload)
    assert error.value.errors()[0]["loc"] == ("created_at",)


def test_json_schema_exposes_the_request_response_contract():
    request = RestaurantCreate.model_json_schema()
    assert set(request["required"]) == {"name", "currency", "timezone"}
    assert request["additionalProperties"] is False
    assert request["properties"]["name"]["maxLength"] == 150
    assert request["properties"]["currency"]["pattern"] == "^[A-Z]{3}$"
    assert request["properties"]["timezone"]["maxLength"] == 64
    response = RestaurantRead.model_json_schema()
    assert set(response["required"]) == {
        "id", "name", "currency", "timezone", "created_at"
    }
    assert response["properties"]["created_at"]["format"] == "date-time"


@pytest.mark.parametrize("changes", [
    {"name": "  Renamed Cafe  "}, {"currency": "NPR"}, {"timezone": "Asia/Kathmandu"},
    {"name": "Cafe", "currency": "USD", "timezone": "UTC"},
])
def test_update_preserves_only_supplied_fields(changes):
    update = RestaurantUpdate(**changes)
    assert update.model_dump(exclude_unset=True) == {
        field: value.strip() for field, value in changes.items()
    }


@pytest.mark.parametrize("changes", [
    {}, {"name": None}, {"currency": None}, {"timezone": None},
    {"name": "Cafe", "currency": None},
    {"name": " "}, {"name": "x" * 151}, {"name": 42},
    {"currency": "usd"}, {"currency": "USDD"}, {"currency": True},
    {"timezone": "Invalid/Zone"}, {"timezone": "../UTC"}, {"timezone": 123},
    {"name": "Cafe", "id": 1}, {"created_at": "2026-01-01T00:00:00Z"},
    {"unexpected": "value"},
])
def test_update_rejects_invalid_or_server_managed_fields(changes):
    with pytest.raises(ValidationError):
        RestaurantUpdate(**changes)


def test_update_json_schema_exposes_optional_nonnullable_fields():
    schema = RestaurantUpdate.model_json_schema()
    assert not schema.get("required")
    assert schema["additionalProperties"] is False
    assert schema["minProperties"] == 1
    assert set(schema["properties"]) == {"name", "currency", "timezone"}
    for field in schema["properties"].values():
        assert field["type"] == "string"
