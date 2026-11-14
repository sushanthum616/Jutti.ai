"""Read completed orders from one configured Square Sandbox location."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import json
import re
from time import monotonic
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx


_SEARCH_URL = "https://connect.squareupsandbox.com/v2/orders/search"
_SQUARE_VERSION = "2026-09-16"
_MAX_PAGES = 10
_PAGE_SIZE = 100
_MAX_PAGE_BYTES = 2 * 1024 * 1024
_MAX_AMOUNT = (1 << 63) - 1
_TOTAL_BUDGET = 15.0
_PHASE_TIMEOUT = 3.0
_OPAQUE_ID = re.compile(r"[A-Za-z0-9_-]{1,192}")
_CURRENCY = re.compile(r"[A-Z]{3}")
_CLOSED_AT = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.(?P<fraction>\d{1,9}))?(?:Z|[+-]\d{2}:\d{2})"
)


class SquareSandboxPreviewError(RuntimeError):
    """The bounded preview could not be completed reliably."""


@dataclass(frozen=True)
class SquareSandboxOrderPreview:
    order_id: str
    closed_at: datetime
    total_minor_units: int


@dataclass(frozen=True)
class SquareSandboxDayPreview:
    location_id: str
    local_date: date
    timezone: str
    currency: str
    orders: tuple[SquareSandboxOrderPreview, ...]

    @property
    def order_count(self) -> int:
        return len(self.orders)

    @property
    def square_order_total_minor_units(self) -> int:
        return sum(order.total_minor_units for order in self.orders)


def _day_bounds(local_date: date, timezone_name: str) -> tuple[datetime, datetime]:
    try:
        zone = ZoneInfo(timezone_name)
        start = datetime.combine(local_date, time.min, zone)
        end = datetime.combine(local_date + timedelta(days=1), time.min, zone)
        start_utc = start.astimezone(timezone.utc)
        end_utc = end.astimezone(timezone.utc)
        if (start_utc >= end_utc
                or start_utc.astimezone(zone).replace(tzinfo=None) != start.replace(tzinfo=None)
                or end_utc.astimezone(zone).replace(tzinfo=None) != end.replace(tzinfo=None)):
            raise ValueError
        return start_utc, end_utc
    except (TypeError, ValueError, OverflowError, ZoneInfoNotFoundError):
        raise ValueError("Invalid Square Sandbox preview date or timezone.") from None


def _parse_order(raw, location_id, currency, start, end) -> SquareSandboxOrderPreview | None:
    if not isinstance(raw, dict) or raw.get("location_id") != location_id:
        raise SquareSandboxPreviewError("Unexpected Square Sandbox order scope.")
    if raw.get("state") != "COMPLETED":
        raise SquareSandboxPreviewError("Unexpected Square Sandbox order state.")

    timestamp = raw.get("closed_at")
    match = _CLOSED_AT.fullmatch(timestamp) if isinstance(timestamp, str) else None
    if match is None:
        raise SquareSandboxPreviewError("Invalid Square Sandbox order timestamp.")
    fraction = match["fraction"] or ""
    if fraction[6:].strip("0"):
        raise SquareSandboxPreviewError("Unsupported Square Sandbox order timestamp precision.")
    try:
        closed_at = datetime.fromisoformat(timestamp).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise SquareSandboxPreviewError("Invalid Square Sandbox order timestamp.") from None
    if closed_at == end:
        # Square's end time is inclusive. The next midnight belongs to the next day.
        return None
    if not start <= closed_at < end:
        raise SquareSandboxPreviewError("Unexpected Square Sandbox order date.")

    order_id = raw.get("id")
    money = raw.get("total_money")
    if (not isinstance(order_id, str) or not _OPAQUE_ID.fullmatch(order_id)
            or not isinstance(money, dict) or money.get("currency") != currency):
        raise SquareSandboxPreviewError("Invalid Square Sandbox order ID or currency.")
    amount = money.get("amount")
    if type(amount) is not int or not 0 <= amount <= _MAX_AMOUNT:
        raise SquareSandboxPreviewError("Invalid Square Sandbox order total.")
    return SquareSandboxOrderPreview(order_id, closed_at, amount)


def _remaining(deadline: float) -> float:
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise SquareSandboxPreviewError("Square Sandbox preview timed out.")
    return seconds


def _fetch_page(client, body, deadline):
    timeout = min(_PHASE_TIMEOUT, _remaining(deadline))
    try:
        with client.stream("POST", _SEARCH_URL, json=body, timeout=timeout) as response:
            if response.status_code != 200:
                raise SquareSandboxPreviewError("Square Sandbox order search failed.")
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise SquareSandboxPreviewError("Unsupported Square Sandbox response encoding.")
            payload = bytearray()
            for chunk in response.iter_bytes():
                _remaining(deadline)
                if len(payload) + len(chunk) > _MAX_PAGE_BYTES:
                    raise SquareSandboxPreviewError("Square Sandbox response exceeded the size limit.")
                payload.extend(chunk)
        page = json.loads(payload)
    except httpx.HTTPError:
        raise SquareSandboxPreviewError("Square Sandbox order search failed.") from None
    except (ValueError, RecursionError):
        raise SquareSandboxPreviewError("Invalid Square Sandbox order search response.") from None
    if not isinstance(page, dict) or page.get("errors") or "order_entries" in page:
        raise SquareSandboxPreviewError("Invalid Square Sandbox order search response.")
    _remaining(deadline)
    return page


def preview_square_sandbox_orders(
    *,
    access_token: str,
    location_id: str,
    local_date: date,
    timezone_name: str,
    currency: str,
) -> SquareSandboxDayPreview:
    """Use a server-selected location and scoped Sandbox token.

    This internal reader does not authorize callers or open a database session.
    The caller must supply an operator-configured location and currency, and own
    authorization and token handling. Returned amounts are Square order totals.
    The total budget rejects late results between reads; it cannot interrupt
    an in-flight HTTPX read, which has its own inactivity timeout.
    """
    if (not isinstance(access_token, str) or not 1 <= len(access_token) <= 2048
            or any(not 33 <= ord(char) <= 126 for char in access_token)
            or not isinstance(location_id, str) or not _OPAQUE_ID.fullmatch(location_id)
            or not isinstance(currency, str) or not _CURRENCY.fullmatch(currency)
            or type(local_date) is not date):
        raise ValueError("Invalid Square Sandbox preview configuration.")

    start, end = _day_bounds(local_date, timezone_name)
    deadline = monotonic() + _TOTAL_BUDGET
    body = {
        "location_ids": [location_id],
        "limit": _PAGE_SIZE,
        "return_entries": False,
        "query": {
            "filter": {
                "state_filter": {"states": ["COMPLETED"]},
                "date_time_filter": {"closed_at": {
                    "start_at": start.isoformat(), "end_at": end.isoformat(),
                }},
            },
            "sort": {"sort_field": "CLOSED_AT", "sort_order": "ASC"},
        },
    }
    orders = {}
    seen_cursors = set()
    with httpx.Client(
        headers={
            "Authorization": f"Bearer {access_token}",
            "Square-Version": _SQUARE_VERSION,
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
        follow_redirects=False,
        trust_env=False,
    ) as client:
        for _ in range(_MAX_PAGES):
            page = _fetch_page(client, body, deadline)
            rows = page.get("orders", [])
            if not isinstance(rows, list) or len(rows) > _PAGE_SIZE:
                raise SquareSandboxPreviewError("Invalid Square Sandbox order page.")
            for raw in rows:
                order = _parse_order(raw, location_id, currency, start, end)
                if order is None:
                    continue
                if order.order_id in orders:
                    raise SquareSandboxPreviewError("Duplicate Square Sandbox order in preview.")
                orders[order.order_id] = order

            cursor = page.get("cursor")
            if cursor is None or cursor == "":
                _remaining(deadline)
                return SquareSandboxDayPreview(
                    location_id, local_date, timezone_name, currency, tuple(orders.values())
                )
            if (not isinstance(cursor, str) or not 1 <= len(cursor) <= 4096
                    or cursor in seen_cursors):
                raise SquareSandboxPreviewError("Invalid Square Sandbox pagination cursor.")
            seen_cursors.add(cursor)
            body["cursor"] = cursor

    raise SquareSandboxPreviewError("Square Sandbox preview exceeded the page limit.")
