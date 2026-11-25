"""Pure page integrity and work bounds; substituted rows only, no database access."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.schemas.saved_orders import SavedOrderRead, SavedOrdersRead
from app.services import saved_orders as service

STAMP = datetime(2026, 1, 15, 12, tzinfo=timezone(timedelta(hours=-8)))


def row(identifier, **changes):
    return dict(id=identifier, restaurant_id=11, status="open", created_at=STAMP,
                completed_at=None, **changes)


@pytest.fixture
def records(monkeypatch):
    fetch = Mock(return_value=[])
    monkeypatch.setattr(service, "get_saved_order_rows", fetch)
    return fetch


@pytest.mark.parametrize("ids,limit,cursor", [
    ([], 50, None), ([30], 1, None), ([30, 20], 1, 30),
    ([30, 20], 2, None), ([30, 20, 10], 2, 20),
])
def test_exact_pages_lookahead_and_minimal_utc_wire_contract(records, ids, limit, cursor):
    records.return_value = [row(i) for i in ids]
    page = service.get_saved_orders_page(object(), 11, limit=limit, before_order_id=40)
    assert page.restaurant_id == 11 and page.limit == limit
    assert [order.id for order in page.orders] == ids[:limit]
    assert page.next_before_order_id == cursor
    if ids:
        assert page.model_dump(mode="json")["orders"][0] == {
            "id": ids[0], "status": "open", "created_at": "2026-01-15T20:00:00Z",
            "completed_at": None,
        }
    assert records.call_args.kwargs == dict(limit=limit, before_order_id=40)


@pytest.mark.parametrize("limit,before,restaurant", [
    (0, None, 11), (101, None, 11), (True, None, 11), (1.0, None, 11),
    (1, 0, 11), (1, True, 11), (1, 2147483648, 11), (1, None, False),
])
def test_invalid_internal_inputs_never_reach_repository(records, limit, before, restaurant):
    with pytest.raises((ValueError, ValidationError)):
        service.get_saved_orders_page(object(), restaurant, limit=limit, before_order_id=before)
    records.assert_not_called()


@pytest.mark.parametrize("rows", [
    [row(20), row(20)], [row(10), row(20)],
    [row(20), dict(row(10), restaurant_id=22)],
    [row(20), dict(row(10), status="paid")],
    [row(20), dict(row(10), created_at=STAMP.replace(tzinfo=None))],
    [row(20), dict(row(10), id=True)],
    [row(20), row(10), row(5)],  # limit1 fetch must never return more than2
    [row(40)],
])
def test_corrupt_or_foreign_rows_including_hidden_lookahead_fail_closed(records, rows):
    records.return_value = rows
    with pytest.raises((service.SavedOrdersInconsistent, ValidationError)):
        service.get_saved_orders_page(object(), 11, limit=1, before_order_id=40)


def test_caller_gets_original_repository_failure_not_a_plausible_empty_page(records):
    records.side_effect = RuntimeError("synthetic repository failure")
    with pytest.raises(RuntimeError):
        service.get_saved_orders_page(object(), 11)


@pytest.mark.parametrize("changes", [
    {"orders": (SavedOrderRead(**{k: v for k, v in row(1).items() if k != "restaurant_id"}),) * 2},
    {"limit": True}, {"next_before_order_id": 5},
    {"restaurant_id": True},
])
def test_response_contract_rejects_inconsistent_pages(changes):
    values = dict(restaurant_id=11, orders=(), limit=1, next_before_order_id=None)
    with pytest.raises(ValidationError):
        SavedOrdersRead(**dict(values, **changes))


def test_schema_revalidates_bypassed_instances():
    bad = SavedOrderRead.model_construct(id=True, status="open", created_at=STAMP, completed_at=None)
    with pytest.raises(ValidationError):
        SavedOrdersRead(restaurant_id=11, orders=(bad,), limit=1, next_before_order_id=None)
