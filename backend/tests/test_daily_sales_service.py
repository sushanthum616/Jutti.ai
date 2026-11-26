"""Daily sales calculator: same rules as the dashboard summary, split by local day."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from app.models import Order, OrderItem, Restaurant
from app.schemas import DashboardSummaryQuery
from app.services.daily_sales import DailySalesConsistencyError, calculate_daily_sales
from app.services.dashboard_summary import calculate_dashboard_summary

RESTAURANT = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
_ids = iter(range(1, 10_000))


def order(completed_at, status="completed", restaurant_id=1):
    oid = next(_ids)
    return Order(id=oid, restaurant_id=restaurant_id, status=status,
                 created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                 completed_at=completed_at, recorded_by_user_id=None)


def line(parent, price, quantity=1, menu_restaurant_id=1):
    item = OrderItem(id=next(_ids), restaurant_id=parent.restaurant_id, order_id=parent.id,
                     menu_item_id=1, quantity=quantity, sale_price=Decimal(price))
    return (parent, item, menu_restaurant_id)


def period(start, end):
    return DashboardSummaryQuery(start_date=start, end_date=end)


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_every_day_listed_with_zero_days_and_local_dates():
    a = order(utc(2026, 1, 15, 18, 30))  # Jan 15 10:30 PT
    late = order(utc(2026, 1, 16, 7, 30))  # Jan 15 23:30 PT, still Jan 15 locally
    next_day = order(utc(2026, 1, 16, 8, 30))  # Jan 16 00:30 PT
    rows = [line(a, "11.50", 2), line(a, "4.00"), line(late, "3.25"), line(next_day, "9.99")]

    result = calculate_daily_sales(RESTAURANT, period("2026-01-14", "2026-01-17"), rows)

    assert [(d.date, d.completed_order_count, d.sales_revenue) for d in result.days] == [
        (date(2026, 1, 14), 0, Decimal("0")),
        (date(2026, 1, 15), 2, Decimal("30.25")),
        (date(2026, 1, 16), 1, Decimal("9.99")),
        (date(2026, 1, 17), 0, Decimal("0")),
    ]
    body = result.model_dump(mode="json")
    assert body["days"][0]["sales_revenue"] == "0.00"
    assert body["days"][1]["sales_revenue"] == "30.25"
    assert (body["currency"], body["timezone"]) == ("USD", "America/Los_Angeles")


def test_open_cancelled_foreign_and_out_of_range_orders_are_left_out():
    keep = order(utc(2026, 1, 15, 20))
    rows = [
        line(keep, "5.00"),
        line(order(utc(2026, 1, 15, 20), status="open"), "100.00"),
        line(order(utc(2026, 1, 15, 20), status="cancelled"), "100.00"),
        line(order(utc(2026, 1, 15, 20), restaurant_id=2), "100.00", menu_restaurant_id=2),
        line(order(utc(2026, 2, 1, 20)), "100.00"),
    ]
    result = calculate_daily_sales(RESTAURANT, period("2026-01-15", "2026-01-15"), rows)
    assert [(d.completed_order_count, d.sales_revenue) for d in result.days] == [(1, Decimal("5.00"))]


def test_days_always_add_up_to_the_dashboard_summary():
    rows = []
    start = utc(2026, 3, 1, 9)
    for n in range(60):  # spans the March DST change in Los Angeles
        parent = order(start + timedelta(hours=11 * n))
        rows += [line(parent, f"{(n % 7) + 1}.{n % 100:02d}", (n % 3) + 1), line(parent, "0.05")]
    window = period("2026-03-02", "2026-03-20")

    daily = calculate_daily_sales(RESTAURANT, window, rows)
    summary = calculate_dashboard_summary(RESTAURANT, window, rows)

    assert sum(d.completed_order_count for d in daily.days) == summary.completed_order_count > 0
    assert sum(d.sales_revenue for d in daily.days) == summary.sales_revenue


@pytest.mark.parametrize("corrupt", [
    lambda: [(order(None), None, None)],  # completed with no completion time
    lambda: [(order(utc(2026, 1, 15, 20)), None, None)],  # completed with no items
    lambda: [line(order(utc(2026, 1, 15, 20)), "1.00", menu_restaurant_id=2)],  # foreign menu item
    lambda: [line(order(utc(2026, 1, 15, 20)), "1.00", menu_restaurant_id=None)],  # missing menu item
])
def test_inconsistent_rows_fail_the_report_like_the_summary(corrupt):
    rows = corrupt()
    with pytest.raises(DailySalesConsistencyError):
        calculate_daily_sales(RESTAURANT, period("2026-01-15", "2026-01-15"), rows)


def test_duplicate_item_rows_fail():
    parent = order(utc(2026, 1, 15, 20))
    row = line(parent, "1.00")
    with pytest.raises(DailySalesConsistencyError):
        calculate_daily_sales(RESTAURANT, period("2026-01-15", "2026-01-15"), [row, row])
