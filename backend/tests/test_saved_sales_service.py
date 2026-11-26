"""Saved-sale integrity, civil dates and snapshot ownership without connections."""
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.models import Restaurant
from app.schemas.saved_sales import SavedSalesQuery, SavedSalesSummaryRead
from app.services import saved_sales as service
from app.services.dashboard_summary import DashboardSummaryConsistencyError
from test_dashboard_summary_calculations import item, order
from test_inventory_movement_history_service import fresh_session


def period(day="2026-01-15", end=None):
    return SavedSalesQuery(start_date=day, end_date=end or day)


def restaurant(zone="America/Los_Angeles"):
    return Restaurant(id=1, name="Synthetic", currency="USD", timezone=zone)


@pytest.mark.parametrize("start,end", [
    ("2026-01-01", "2026-02-01"), ("2026-02-01", "2026-01-01"),
    ("2026-02-30", "2026-03-01"), ("2026-1-01", "2026-01-01"),
    ("2026-01-01T00:00:00Z", "2026-01-01"), (True, "2026-01-01"),
])
def test_invalid_calendar_ranges_are_rejected(start, end):
    with pytest.raises(ValidationError):
        SavedSalesQuery(start_date=start, end_date=end)


def test_31_inclusive_days_and_explicit_coverage_on_exact_money():
    query = period("2026-01-01", "2026-01-31")
    rows = [(order(), item(quantity=2, price="11.50"), 1), (order(), item(2, price="4.00"), 1)]
    result = service.build_saved_sales_summary(1, restaurant(), query, rows)
    assert result.completed_order_count == 1
    assert result.model_dump(mode="json")["sales_revenue"] == "27.00"
    assert result.calculation_basis == "saved_completed_order_items"
    assert result.source_coverage == "not_established"
    empty = service.build_saved_sales_summary(1, restaurant(), period(), [])
    assert empty.completed_order_count == 0 and empty.source_coverage == "not_established"


@pytest.mark.parametrize("zone,day,instants,expected", [
    ("America/Los_Angeles", "2026-03-08", ["2026-03-08T07:59:59Z", "2026-03-08T08:00:00Z", "2026-03-09T06:59:59Z", "2026-03-09T07:00:00Z"], 2),
    ("America/Los_Angeles", "2026-11-01", ["2026-11-01T06:59:59Z", "2026-11-01T08:30:00Z", "2026-11-01T09:30:00Z", "2026-11-02T08:00:00Z"], 2),
    ("America/Havana", "2026-11-01", ["2026-11-01T04:30:00Z", "2026-11-01T05:30:00Z"], 2),
    ("Pacific/Apia", "2011-12-30", ["2011-12-30T09:59:59Z", "2011-12-30T10:00:00Z"], 0),
    ("Asia/Kathmandu", "2026-01-16", ["2026-01-15T18:15:00Z"], 1),
])
def test_candidate_envelope_keeps_local_day_truth_across_dst_midnight_and_skipped_dates(zone, day, instants, expected):
    query = period(day)
    start, end = service.candidate_window(query)
    rows = [(order(i, completed=stamp), item(i, order_id=i), 1) for i, stamp in enumerate(instants, 1)]
    assert all(start <= row[0].completed_at < end for row in rows)
    result = service.build_saved_sales_summary(1, restaurant(zone), query, rows)
    assert result.completed_order_count == expected
    assert result.sales_revenue == Decimal("4.00") * expected


@pytest.mark.parametrize("day", ["0001-01-01", "9999-12-31"])
def test_unrepresentable_envelope_rejected_before_touching_session(day):
    session = Mock()
    with pytest.raises(service.SavedSalesError, match="invalid_period"):
        service.get_saved_sales_summary(session, 1, period(day))
    assert not session.mock_calls


@pytest.mark.parametrize("rows", [
    [(order(restaurant_id=2), item(), 1)],
    [(order(status="open"), item(), 1)],
    [(order(), None, None)],
    [(order(), item(restaurant_id=2), 1)],
    [(order(), item(), 2)],
    [(order(completed=None), item(), 1)],
])
def test_inconsistent_parent_and_child_rows_never_become_partial_totals(rows):
    with pytest.raises((DashboardSummaryConsistencyError, ValidationError)):
        service.build_saved_sales_summary(1, restaurant(), period(), rows)


def test_over_cap_refuses_even_when_extra_candidates_are_outside_selected_day(monkeypatch):
    monkeypatch.setattr(service, "MAX_SALES_ROWS", 1)
    rows = [(order(), item(), 1), (order(2, completed="2026-01-16T08:00:00Z"), item(2, order_id=2), 1)]
    with pytest.raises(service.SavedSalesError, match="capacity_exceeded"):
        service.build_saved_sales_summary(1, restaurant(), period(), rows)


@pytest.mark.parametrize("state", ["transaction", "new", "dirty", "deleted", "non_postgresql"])
def test_does_not_take_ownership_of_borrowed_work_or_wrong_engine(state):
    session = fresh_session()
    if state == "transaction": session.in_transaction.return_value = True
    elif state == "non_postgresql": session.get_bind.return_value.dialect.name = "sqlite"
    else: setattr(session, state, [object()])
    with pytest.raises(service.SavedSalesError):
        service.get_saved_sales_summary(session, 1, period())
    session.connection.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize("failure", [None, "null_completion", "missing_restaurant", "repository"])
def test_owns_read_only_repeatable_snapshot_and_always_releases_it(monkeypatch, failure):
    session = fresh_session()
    metadata = Mock(return_value=None if failure == "missing_restaurant" else restaurant())
    missing = Mock(return_value=failure == "null_completion")
    rows = Mock(return_value=[])
    if failure == "repository": rows.side_effect = RuntimeError("synthetic failure")
    monkeypatch.setattr(service, "get_restaurant_by_id", metadata)
    monkeypatch.setattr(service, "incomplete_completed_order", missing)
    monkeypatch.setattr(service, "get_saved_sales_rows", rows)
    if failure:
        with pytest.raises((service.SavedSalesError, DashboardSummaryConsistencyError, RuntimeError)):
            service.get_saved_sales_summary(session, 1, period())
    else:
        result = service.get_saved_sales_summary(session, 1, period())
        assert result.sales_revenue == 0
        assert rows.call_args.kwargs == {"row_limit": 10000}
    session.connection.assert_called_once_with(execution_options={"isolation_level": "REPEATABLE READ"})
    assert [str(c.args[0]) for c in session.execute.call_args_list] == [
        "SET TRANSACTION READ ONLY", "SET LOCAL statement_timeout = '5s'", "SET LOCAL lock_timeout = '1s'",
    ]
    session.rollback.assert_called_once_with()
    session.commit.assert_not_called()
    session.flush.assert_not_called()
    if failure in {"null_completion", "missing_restaurant"}: rows.assert_not_called()


def test_response_revalidates_bypassed_provenance_and_period():
    values = dict(restaurant_id=1, currency="USD", timezone="UTC", start_date=date(2026,1,1), end_date=date(2026,1,1), completed_order_count=0, sales_revenue=Decimal("0"))
    for changes in ({"source_coverage":"complete"}, {"end_date":date(2026,2,1)}, {"sales_revenue":Decimal("0.001")}):
        bad = SavedSalesSummaryRead.model_construct(**dict(values, **changes))
        with pytest.raises(ValidationError): SavedSalesSummaryRead.model_validate(bad)
