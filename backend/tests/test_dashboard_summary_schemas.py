from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
import json

import pytest
from pydantic import ValidationError

from app.schemas import DashboardSummaryQuery, DashboardSummaryRead


@pytest.fixture
def payload():
    return {
        "restaurant_id": 1,
        "currency": "USD",
        "timezone": "America/Los_Angeles",
        "start_date": date(2026, 1, 15),
        "end_date": date(2026, 1, 15),
        "completed_order_count": 1,
        "sales_revenue": Decimal("27.00"),
    }


@pytest.mark.parametrize(("start", "end"), [
    ("2026-01-15", "2026-01-15"),
    ("2024-01-01", "2024-12-31"),
    ("2025-01-01", "2026-01-01"),
    ("2026-03-08", "2026-03-08"),
    ("2026-11-01", "2026-11-01"),
])
def test_query_accepts_same_day_and_up_to_366_inclusive_calendar_days(start, end):
    query = DashboardSummaryQuery(start_date=start, end_date=end)
    assert type(query.start_date) is date
    assert query.start_date == date.fromisoformat(start)
    assert query.model_dump(mode="json") == {"start_date": start, "end_date": end}


@pytest.mark.parametrize(("start", "end"), [
    ("2026-01-16", "2026-01-15"),
    ("2024-01-01", "2025-01-01"),
    ("2025-01-01", "2026-01-02"),
])
def test_query_rejects_reversed_or_367_day_ranges(start, end):
    with pytest.raises(ValidationError):
        DashboardSummaryQuery(start_date=start, end_date=end)


@pytest.mark.parametrize("field", ["start_date", "end_date"])
@pytest.mark.parametrize("value", [
    None, True, 0, 1768435200, 1768435200.0,
    datetime(2026, 1, 15), datetime(2026, 1, 15, tzinfo=timezone.utc),
    b"2026-01-15", "", "20260115", "2026-1-15", "2026-01-5",
    "2026-01-15T00:00:00", "2026-01-15T00:00:00Z",
    " 2026-01-15", "2026-01-15 ", "2026-02-29", "2026-13-01",
    "0000-01-01", "２０２６-０１-１５", ["2026-01-15", "2026-01-16"],
])
def test_query_rejects_coercion_and_noncanonical_dates(field, value):
    values = {"start_date": "2026-01-15", "end_date": "2026-01-15", field: value}
    with pytest.raises(ValidationError) as error:
        DashboardSummaryQuery(**values)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["start_date", "end_date"])
def test_query_requires_both_dates(field):
    values = {"start_date": "2026-01-15", "end_date": "2026-01-15"}
    del values[field]
    with pytest.raises(ValidationError):
        DashboardSummaryQuery(**values)


@pytest.mark.parametrize(("field", "value"), [
    ("period", "7d"), ("status", "completed"), ("timezone", "UTC"),
])
def test_query_rejects_unsupported_parameters(field, value):
    with pytest.raises(ValidationError) as error:
        DashboardSummaryQuery(
            start_date="2026-01-15", end_date="2026-01-15", **{field: value},
        )
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_response_matches_documented_example_without_mutating_input(payload):
    before = payload.copy()
    response = DashboardSummaryRead(**payload)
    assert json.loads(response.model_dump_json()) == {
        **payload,
        "start_date": "2026-01-15",
        "end_date": "2026-01-15",
        "sales_revenue": "27.00",
    }
    assert payload == before
    assert response.model_dump()["sales_revenue"] is payload["sales_revenue"]


@pytest.mark.parametrize(("value", "expected"), [
    ("0", "0.00"), ("-0.00", "0.00"), ("12.3", "12.30"),
    ("1.2300", "1.23"), ("100000000.00", "100000000.00"),
    ("214748364678525163.53", "214748364678525163.53"),
    ("123456789012345678901234567890.12", "123456789012345678901234567890.12"),
])
def test_revenue_is_exact_and_not_limited_to_individual_price_precision(payload, value, expected):
    payload["sales_revenue"] = Decimal(value)
    response = DashboardSummaryRead(**payload)
    assert response.sales_revenue == Decimal(value)
    assert isinstance(response.model_dump()["sales_revenue"], Decimal)
    assert response.model_dump(mode="json")["sales_revenue"] == expected


@pytest.mark.parametrize("value", [
    Decimal("-0.01"), Decimal("0.001"), Decimal("1.999"),
    Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity"),
    Decimal("123456789012345678901234567890.123"),
    1, 1.2, True, "27.00", None,
])
def test_revenue_rejects_invalid_values_without_rounding(payload, value):
    payload["sales_revenue"] = value
    with pytest.raises(ValidationError) as error:
        DashboardSummaryRead(**payload)
    assert error.value.errors()[0]["loc"] == ("sales_revenue",)


@pytest.mark.parametrize("value", [-1, True, 1.0, "1", None])
def test_order_count_requires_a_nonnegative_integer(payload, value):
    payload["completed_order_count"] = value
    with pytest.raises(ValidationError):
        DashboardSummaryRead(**payload)


def test_zero_sales_and_large_order_counts_have_no_invented_price_bound(payload):
    payload.update(completed_order_count=0, sales_revenue=Decimal("0"))
    assert DashboardSummaryRead(**payload).model_dump(mode="json")["sales_revenue"] == "0.00"
    payload["completed_order_count"] = 2147483647
    assert DashboardSummaryRead(**payload).completed_order_count == 2147483647


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, 1.0, "1", None])
def test_restaurant_id_is_a_positive_postgresql_integer(payload, value):
    payload["restaurant_id"] = value
    with pytest.raises(ValidationError):
        DashboardSummaryRead(**payload)


@pytest.mark.parametrize(("field", "value"), [
    ("currency", "usd"), ("currency", "US"), ("currency", "USDD"),
    ("currency", " USD"), ("currency", 123),
    ("timezone", "Not/AZone"), ("timezone", ""), ("timezone", 123),
])
def test_reporting_context_reuses_restaurant_validation(payload, field, value):
    payload[field] = value
    with pytest.raises(ValidationError) as error:
        DashboardSummaryRead(**payload)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", [
    "restaurant_id", "currency", "timezone", "start_date", "end_date",
    "completed_order_count", "sales_revenue",
])
@pytest.mark.parametrize("null", [False, True])
def test_response_requires_every_field_and_disallows_null(payload, field, null):
    if null:
        payload[field] = None
    else:
        del payload[field]
    with pytest.raises(ValidationError):
        DashboardSummaryRead(**payload)


def test_response_also_enforces_date_range(payload):
    payload["end_date"] = date(2026, 1, 14)
    with pytest.raises(ValidationError):
        DashboardSummaryRead(**payload)
    payload.update(start_date=date(2024, 1, 1), end_date=date(2025, 1, 1))
    with pytest.raises(ValidationError):
        DashboardSummaryRead(**payload)


@pytest.mark.parametrize("extra", ["profit", "trend", "period", "metrics"])
def test_response_rejects_fields_from_the_richer_frontend_proposal(payload, extra):
    with pytest.raises(ValidationError) as error:
        DashboardSummaryRead(**payload, **{extra: []})
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_json_round_trip_preserves_dates_decimal_and_integer_count(payload):
    response = DashboardSummaryRead(**payload)
    restored = DashboardSummaryRead.model_validate_json(response.model_dump_json())
    assert restored == response
    assert type(restored.start_date) is date
    assert isinstance(restored.sales_revenue, Decimal)
    assert type(restored.completed_order_count) is int


def test_serialization_schema_has_required_fields_and_canonical_wire_types(payload):
    query = DashboardSummaryQuery.model_json_schema()
    assert set(query["required"]) == {"start_date", "end_date"}
    assert query["additionalProperties"] is False
    schema = DashboardSummaryRead.model_json_schema(mode="serialization")
    assert set(schema["required"]) == set(payload)
    assert schema["additionalProperties"] is False
    properties = schema["properties"]
    assert properties["sales_revenue"]["type"] == "string"
    assert properties["completed_order_count"]["type"] == "integer"
    assert properties["completed_order_count"]["minimum"] == 0
    assert properties["restaurant_id"]["maximum"] == 2147483647
    for field in ["start_date", "end_date"]:
        assert properties[field]["type"] == "string"
        assert properties[field]["format"] == "date"


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_cent_validation_does_not_depend_on_decimal_working_precision(payload, precision):
    with localcontext() as context:
        context.prec = precision
        payload["sales_revenue"] = Decimal("123456789012345678901234567890.1200")
        response = DashboardSummaryRead(**payload)
        assert response.model_dump(mode="json")["sales_revenue"] == "123456789012345678901234567890.12"
        payload["sales_revenue"] = Decimal("123456789012345678901234567890.123")
        with pytest.raises(ValidationError):
            DashboardSummaryRead(**payload)
