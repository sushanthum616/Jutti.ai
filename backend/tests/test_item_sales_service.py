"""Item sales calculator: the summary's rules, grouped by menu item."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from app.models import Order, OrderItem, Restaurant
from app.schemas import DashboardSummaryQuery
from app.schemas.item_sales import ItemSalesQuery
from app.services.dashboard_summary import calculate_dashboard_summary
from app.services.item_sales import ItemSalesConsistencyError, calculate_item_sales

RESTAURANT = Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")
NAMES = {1: "Naan", 2: "Pilau Rice", 3: "Tikka Masala", 4: "Bhaji"}
_ids = iter(range(1, 10_000))


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def order(completed_at, status="completed"):
    return Order(id=next(_ids), restaurant_id=1, status=status,
                 created_at=utc(2026, 1, 1), completed_at=completed_at, recorded_by_user_id=None)


def line(parent, menu_id, price, quantity=1, menu_restaurant_id=1):
    item = OrderItem(id=next(_ids), restaurant_id=1, order_id=parent.id, menu_item_id=menu_id,
                     quantity=quantity, sale_price=Decimal(price))
    return (parent, item, menu_restaurant_id)


def query(start="2026-01-15", end="2026-01-15", limit=10):
    return ItemSalesQuery(start_date=start, end_date=end, limit=limit)


def test_ranks_items_by_units_with_orders_revenue_and_range_totals():
    a, b = order(utc(2026, 1, 15, 20)), order(utc(2026, 1, 16, 7, 30))  # both Jan 15 local
    rows = [line(a, 1, "1.95", 3), line(a, 3, "8.95"), line(b, 1, "1.95"), line(b, 2, "2.50", 2),
            line(order(utc(2026, 1, 15, 20), status="cancelled"), 4, "99.00", 50)]

    result = calculate_item_sales(RESTAURANT, query(), rows, NAMES)

    assert [(i.name, i.units_sold, i.order_count, i.sales_revenue) for i in result.items] == [
        ("Naan", 4, 2, Decimal("7.80")),
        ("Pilau Rice", 2, 1, Decimal("5.00")),
        ("Tikka Masala", 1, 1, Decimal("8.95")),
    ]
    assert (result.completed_order_count, result.sales_revenue, result.items_sold) == (2, Decimal("21.75"), 3)
    assert result.model_dump(mode="json")["items"][0]["sales_revenue"] == "7.80"


def test_limit_keeps_totals_for_the_whole_range_and_ties_break_by_revenue_then_id():
    a = order(utc(2026, 1, 15, 20))
    rows = [line(a, 4, "1.00"), line(a, 2, "3.00"), line(a, 3, "3.00"), line(a, 1, "9.00", 2)]
    result = calculate_item_sales(RESTAURANT, query(limit=2), rows, NAMES)
    assert [i.menu_item_id for i in result.items] == [1, 2]  # 2 units first; then 3.00 tie -> lower id
    assert (result.items_sold, result.sales_revenue) == (4, Decimal("25.00"))


def test_totals_always_equal_the_dashboard_summary():
    rows = []
    for n in range(80):
        parent = order(utc(2026, 3, 1, 9) + timedelta(hours=9 * n))
        rows += [line(parent, (n % 4) + 1, f"{(n % 6) + 1}.{n % 100:02d}", (n % 3) + 1),
                 line(parent, ((n + 1) % 4) + 1, "0.05")]
    window = {"start_date": "2026-03-02", "end_date": "2026-03-20"}

    items = calculate_item_sales(RESTAURANT, ItemSalesQuery(**window, limit=500), rows, NAMES)
    summary = calculate_dashboard_summary(RESTAURANT, DashboardSummaryQuery(**window), rows)

    assert items.completed_order_count == summary.completed_order_count > 0
    assert items.sales_revenue == summary.sales_revenue
    assert sum(i.sales_revenue for i in items.items) == summary.sales_revenue


def test_empty_range_is_zero_not_an_error():
    result = calculate_item_sales(RESTAURANT, query(), [], NAMES)
    assert (result.items, result.items_sold, result.completed_order_count) == ([], 0, 0)
    assert result.model_dump(mode="json")["sales_revenue"] == "0.00"


@pytest.mark.parametrize("make_rows, names", [
    (lambda: [(order(None), None, None)], NAMES),  # completed, no completion time
    (lambda: [(order(utc(2026, 1, 15, 20)), None, None)], NAMES),  # completed, no items
    (lambda: [line(order(utc(2026, 1, 15, 20)), 1, "1.00", menu_restaurant_id=2)], NAMES),  # foreign menu
    (lambda: [line(order(utc(2026, 1, 15, 20)), 1, "1.00")], {}),  # sold item with no saved name
])
def test_inconsistent_data_fails_the_report(make_rows, names):
    with pytest.raises(ItemSalesConsistencyError):
        calculate_item_sales(RESTAURANT, query(), make_rows(), names)


@pytest.mark.parametrize("limit", [0, 501])
def test_limit_is_bounded(limit):
    with pytest.raises(ValueError):
        query(limit=limit)
