from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from agents.manager_graph import build_system_prompt
from agents.schemas.sales import SalesSummary
from agents.tools.periods import PERIODS
from agents.tools.sales_tools import (
    fetch_sales_summary,
    get_sales_for_dates,
    get_sales_for_period,
    sales_summary_for,
)

VALID_BODY = {
    "restaurant_id": 1,
    "currency": "USD",
    "timezone": "America/Los_Angeles",
    "start_date": "2026-01-15",
    "end_date": "2026-01-15",
    "completed_order_count": 1,
    "sales_revenue": "27.00",
}


def client_returning(status_code: int, json_body=None, seen: list | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status_code, json=json_body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_success_returns_validated_contract_fields():
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client_returning(200, VALID_BODY))
    assert result == VALID_BODY


def test_request_uses_configured_restaurant_and_dates(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_API_BASE_URL", "http://backend.test/api/v1/")
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "7")
    seen = []
    fetch_sales_summary("2026-01-01", "2026-01-31", client=client_returning(200, VALID_BODY, seen))
    request = seen[0]
    assert request.url.path == "/api/v1/restaurants/7/dashboard/summary"
    assert dict(request.url.params) == {"start_date": "2026-01-01", "end_date": "2026-01-31"}


def test_missing_restaurant_is_reported_unavailable():
    result = fetch_sales_summary(
        "2026-01-15", "2026-01-15", client=client_returning(404, {"detail": "Restaurant not found."})
    )
    assert result["error"] == "data_unavailable"
    assert "not found" in result["detail"]


def test_invalid_dates_explain_the_expected_format():
    result = fetch_sales_summary("2026-01-20", "2026-01-15", client=client_returning(422, {"detail": []}))
    assert result["error"] == "invalid_request"
    assert "YYYY-MM-DD" in result["detail"]


def test_server_error_is_reported_unavailable():
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client_returning(500, {"detail": "x"}))
    assert result["error"] == "data_unavailable"


def test_unreachable_backend_is_reported_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client)
    assert result["error"] == "data_unavailable"
    assert "could not be reached" in result["detail"]


@pytest.mark.parametrize(
    "bad_body",
    [
        {**VALID_BODY, "sales_revenue": "27.001"},
        {**VALID_BODY, "sales_revenue": "-1.00"},
        {**VALID_BODY, "completed_order_count": -1},
        {k: v for k, v in VALID_BODY.items() if k != "sales_revenue"},
        {**VALID_BODY, "unexpected_field": 1},
        [],
    ],
)
def test_malformed_response_never_reaches_the_model(bad_body):
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client_returning(200, bad_body))
    assert result["error"] == "data_unavailable"
    assert "malformed" in result["detail"]


def test_schema_rejects_reversed_date_range():
    with pytest.raises(ValidationError):
        SalesSummary.model_validate({**VALID_BODY, "start_date": "2026-01-20"})


@pytest.mark.parametrize("status", [401, 307, 503])
def test_unexpected_status_is_reported_unavailable(status):
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client_returning(status, {}))
    assert result["error"] == "data_unavailable"
    assert str(status) in result["detail"]


def test_non_json_body_is_reported_malformed():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, text="<html>")))
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client)
    assert result["error"] == "data_unavailable"
    assert "malformed" in result["detail"]


@pytest.mark.parametrize(
    "mismatched_body",
    [
        {**VALID_BODY, "restaurant_id": 2},
        {**VALID_BODY, "start_date": "2026-01-14"},
        {**VALID_BODY, "end_date": "2026-01-16"},
    ],
)
def test_response_for_a_different_request_is_rejected(mismatched_body):
    result = fetch_sales_summary(
        "2026-01-15", "2026-01-15", client=client_returning(200, mismatched_body)
    )
    assert result["error"] == "data_unavailable"
    assert "different request" in result["detail"]


def test_non_integer_restaurant_id_config_is_reported(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "abc")
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client_returning(200, VALID_BODY))
    assert result["error"] == "data_unavailable"
    assert "configuration" in result["detail"]


@pytest.mark.parametrize("base_url", ["http://[::1/api/v1", "http://:99999/api/v1", "not-a-url"])
def test_invalid_base_url_config_is_reported(monkeypatch, base_url):
    monkeypatch.setenv("RESTROPILOT_API_BASE_URL", base_url)
    result = fetch_sales_summary("2026-01-15", "2026-01-15", client=client_returning(200, VALID_BODY))
    assert result["error"] == "data_unavailable"
    assert "configuration" in result["detail"]


def test_named_period_is_resolved_before_calling_backend():
    seen = []
    body = {**VALID_BODY, "start_date": "2026-08-01", "end_date": "2026-08-31"}
    result = sales_summary_for(
        period="last_month", today=date(2026, 9, 26), client=client_returning(200, body, seen)
    )
    assert dict(seen[0].url.params) == {"start_date": "2026-08-01", "end_date": "2026-08-31"}
    assert result["sales_revenue"] == "27.00"


def test_explicit_days_are_sent_as_given():
    seen = []
    sales_summary_for(
        first_day="2026-01-15", last_day="2026-01-15", client=client_returning(200, VALID_BODY, seen)
    )
    assert dict(seen[0].url.params) == {"start_date": "2026-01-15", "end_date": "2026-01-15"}


def test_ambiguous_range_is_rejected_without_calling_backend():
    seen = []
    result = sales_summary_for(
        period="today", first_day="2026-01-15", client=client_returning(200, VALID_BODY, seen)
    )
    assert result["error"] == "invalid_request"
    assert seen == []


def test_period_tool_accepts_only_a_named_period():
    schema = get_sales_for_period.args_schema.model_json_schema()
    assert schema["required"] == ["period"]
    assert set(schema["properties"]) == {"period"}
    assert tuple(schema["properties"]["period"]["enum"]) == PERIODS


def test_dates_tool_requires_both_days_and_nothing_else():
    schema = get_sales_for_dates.args_schema.model_json_schema()
    assert sorted(schema["required"]) == ["first_day", "last_day"]
    assert set(schema["properties"]) == {"first_day", "last_day"}
    assert "included" in schema["properties"]["last_day"]["description"]


def test_system_prompt_states_local_date(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_TIMEZONE", "America/Los_Angeles")
    # 03:00 UTC on Sep 27 is still Sep 26 in Los Angeles.
    prompt = build_system_prompt(datetime(2026, 9, 27, 3, 0, tzinfo=ZoneInfo("UTC")))
    assert "Saturday, 2026-09-26" in prompt
