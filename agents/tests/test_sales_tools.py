from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from agents.manager_graph import build_system_prompt
from agents.schemas.sales import SalesSummary
from agents.tools.sales_tools import fetch_sales_summary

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


def test_system_prompt_states_local_date(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_TIMEZONE", "America/Los_Angeles")
    # 03:00 UTC on Sep 27 is still Sep 26 in Los Angeles.
    prompt = build_system_prompt(datetime(2026, 9, 27, 3, 0, tzinfo=ZoneInfo("UTC")))
    assert "Saturday, 2026-09-26" in prompt
