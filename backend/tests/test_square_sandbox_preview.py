import json
from datetime import date

import httpx
import pytest

from app.services import square_sandbox_preview as square


def order(**changes):
    return {
        "id": "test-order",
        "location_id": "test-location",
        "state": "COMPLETED",
        "closed_at": "2026-11-01T18:01:00Z",
        "total_money": {"amount": 1299, "currency": "USD"},
        **changes,
    }


@pytest.fixture
def square_api(monkeypatch):
    requests = []
    pages = []
    original_client = httpx.Client

    def handler(request):
        requests.append((request, json.loads(request.content)))
        assert pages, "Unplanned HTTP request"
        page = pages.pop(0)
        if isinstance(page, Exception):
            raise page
        if isinstance(page, httpx.Response):
            return page
        return httpx.Response(200, json=page)

    def client(**options):
        assert options["follow_redirects"] is False
        assert options["trust_env"] is False
        return original_client(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr(square.httpx, "Client", client)
    return requests, pages


def preview(**changes):
    return square.preview_square_sandbox_orders(**{
        "access_token": "offline-sandbox-token",
        "location_id": "test-location",
        "local_date": date(2026, 11, 1),
        "timezone_name": "America/Los_Angeles",
        "currency": "USD",
        **changes,
    })


def test_searches_pinned_sandbox_and_reuses_exact_filters_across_pages(square_api):
    requests, pages = square_api
    pages.extend([
        {"orders": [order()], "cursor": "opaque-next-page"},
        {"orders": [
            order(id="test-order-2", closed_at="2026-11-01T18:01:00.123456000Z",
                  total_money={"amount": 701, "currency": "USD"}),
            order(id="next-day", closed_at="2026-11-02T08:00:00Z"),
        ]},
    ])
    result = preview()

    assert result.order_count == 2
    assert result.square_order_total_minor_units == 2000
    assert [entry.order_id for entry in result.orders] == ["test-order", "test-order-2"]
    assert result.orders[1].closed_at.microsecond == 123456
    assert (result.location_id, result.timezone, result.currency) == (
        "test-location", "America/Los_Angeles", "USD",
    )
    assert not pages and len(requests) == 2
    request, body = requests[0]
    assert str(request.url) == "https://connect.squareupsandbox.com/v2/orders/search"
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer offline-sandbox-token"
    assert request.headers["Square-Version"] == "2026-09-16"
    assert body["location_ids"] == ["test-location"]
    assert body["return_entries"] is False
    assert body["query"]["filter"] == {
        "state_filter": {"states": ["COMPLETED"]},
        "date_time_filter": {"closed_at": {
            "start_at": "2026-11-01T07:00:00+00:00",
            "end_at": "2026-11-02T08:00:00+00:00",
        }},
    }
    assert requests[1][1] == {**body, "cursor": "opaque-next-page"}


def test_valid_empty_day_has_zero_orders(square_api):
    _, pages = square_api
    pages.append({})
    result = preview()
    assert result.orders == ()
    assert result.square_order_total_minor_units == 0


@pytest.mark.parametrize("bad_order", [
    order(location_id="foreign-location"),
    order(state="OPEN"),
    order(closed_at="2026-11-01T06:59:59.999Z"),
    order(closed_at="2026-11-02T08:00:00.000001Z"),
    order(closed_at="2026-11-02T08:00:00.000000001Z"),
    order(closed_at="2026-11-01T18:01:00.000000001Z"),
    order(closed_at="2026-11-01T18:01:00"),
    order(closed_at="2026-13-01T18:01:00Z"),
    order(total_money={"amount": True, "currency": "USD"}),
    order(total_money={"amount": -1, "currency": "USD"}),
    order(total_money={"amount": 1, "currency": "EUR"}),
    order(id=""),
])
def test_rejects_invalid_or_foreign_results(square_api, bad_order):
    _, pages = square_api
    pages.append({"orders": [bad_order]})
    with pytest.raises(square.SquareSandboxPreviewError):
        preview()


@pytest.mark.parametrize("bad_page", [
    {"orders": None},
    {"orders": [order()] * 101},
    {"order_entries": []},
    {"errors": [{"detail": "private provider message"}]},
    {"cursor": 99},
    {"orders": [order(), order()]},
])
def test_rejects_invalid_page_without_returning_partial_results(square_api, bad_page):
    _, pages = square_api
    pages.extend([{"orders": [order()], "cursor": "next"}, bad_page])
    with pytest.raises(square.SquareSandboxPreviewError) as error:
        preview()
    assert "private" not in str(error.value)


def test_duplicate_across_distinct_pages_is_rejected(square_api):
    _, pages = square_api
    pages.extend([{"orders": [order()], "cursor": "one"}, {"orders": [order()]}])
    with pytest.raises(square.SquareSandboxPreviewError, match="Duplicate"):
        preview()


@pytest.mark.parametrize("cursors, message", [
    (["repeat", "repeat"], "cursor"),
    ([str(index) for index in range(10)], "page limit"),
])
def test_bounds_pagination(square_api, cursors, message):
    requests, pages = square_api
    pages.extend({"cursor": cursor} for cursor in cursors)
    with pytest.raises(square.SquareSandboxPreviewError, match=message):
        preview()
    assert len(requests) == len(cursors)


@pytest.mark.parametrize("failure", [
    httpx.ReadTimeout("private transport error"),
    httpx.Response(307, headers={"location": "https://example.invalid"}),
    httpx.Response(401, text="private provider error"),
    httpx.Response(429, text="private provider error"),
    httpx.Response(503, text="private provider error"),
    httpx.Response(200, content=b"not-json"),
    httpx.Response(200, content=b" " * (2 * 1024 * 1024 + 1)),
])
def test_fails_without_retry_or_secret_disclosure(square_api, failure):
    requests, pages = square_api
    pages.append(failure)
    with pytest.raises(square.SquareSandboxPreviewError) as error:
        preview()
    assert len(requests) == 1
    assert "private" not in str(error.value)
    assert "offline-sandbox-token" not in str(error.value)


@pytest.mark.parametrize("options", [
    {"access_token": "invalid\r\nheader"},
    {"location_id": "https://example.invalid"},
    {"timezone_name": "Invalid/Zone"},
    {"currency": "usd"},
    {"local_date": "2026-11-01"},
])
def test_invalid_configuration_makes_no_request(square_api, options):
    requests, _ = square_api
    with pytest.raises(ValueError):
        preview(**options)
    assert requests == []


def test_deadline_checked_on_each_streamed_chunk(square_api, monkeypatch):
    _, pages = square_api
    now = 0
    consumed = []

    class SlowPage(httpx.SyncByteStream):
        def __iter__(self):
            nonlocal now
            for index in range(3):
                now += 8
                consumed.append(index)
                yield b" "

    monkeypatch.setattr(square, "monotonic", lambda: now)
    pages.append(httpx.Response(200, stream=SlowPage()))
    with pytest.raises(square.SquareSandboxPreviewError, match="timed out"):
        preview()
    assert consumed == [0, 1]
