from datetime import datetime, timezone
from decimal import Decimal, Inexact, localcontext

import pytest

from app.models import MenuItem, Order, OrderItem, Restaurant
from app.schemas import DashboardSummaryQuery
from app.services.dashboard_summary import (
    DashboardSummaryConsistencyError,
    calculate_dashboard_summary,
)


def order(order_id=1, *, status="completed", completed="2026-01-15T18:30:00+00:00", restaurant_id=1):
    return Order(
        id=order_id,
        restaurant_id=restaurant_id,
        status=status,
        created_at=datetime(2026, 1, 14, 18, tzinfo=timezone.utc),
        completed_at=datetime.fromisoformat(completed) if completed else None,
        recorded_by_user_id=None,
    )


def item(item_id=1, *, order_id=1, restaurant_id=1, quantity=1, price="4.00", menu_item_id=1):
    return OrderItem(
        id=item_id, restaurant_id=restaurant_id, order_id=order_id,
        menu_item_id=menu_item_id, quantity=quantity, sale_price=Decimal(price),
    )


@pytest.fixture
def restaurant():
    return Restaurant(id=1, name="Synthetic restaurant", currency="USD", timezone="America/Los_Angeles")


@pytest.fixture
def period():
    return DashboardSummaryQuery(start_date="2026-01-15", end_date="2026-01-15")


def assert_totals(summary, count, revenue):
    assert summary.completed_order_count == count
    assert summary.model_dump(mode="json")["sales_revenue"] == revenue
    assert isinstance(summary.sales_revenue, Decimal)


def test_seed_golden_case_counts_one_order_not_two_lines_and_excludes_open_sale(restaurant, period):
    completed = order()
    rows = [
        (completed, item(quantity=2, price="11.50"), 1),
        (completed, item(2, menu_item_id=2, price="4.00"), 1),
        (order(2, status="open", completed=None), item(3, order_id=2, price="12.00"), 1),
    ]
    summary = calculate_dashboard_summary(restaurant, period, rows)
    # Independent expectation: 2 bowls at 11.50 + 1 side at 4.00 = 27.00.
    assert_totals(summary, 1, "27.00")
    assert summary.restaurant_id == 1
    assert summary.currency == "USD"
    assert summary.timezone == "America/Los_Angeles"
    assert summary.start_date == summary.end_date == period.start_date


def test_distinct_orders_and_repeated_menu_lines_are_each_counted_correctly(restaurant, period):
    first, second = order(), order(2)
    rows = [
        (first, item(1, quantity=2, price="1.25"), 1),
        (first, item(2, quantity=1, price="1.25"), 1),
        (second, item(3, order_id=2, quantity=3, price="0.10"), 1),
        (second, item(4, order_id=2, price="0.20"), 1),
    ]
    # First order = 3.75, second order = 0.50, not four orders or rounded floats.
    assert_totals(calculate_dashboard_summary(restaurant, period, iter(rows)), 2, "4.25")


def test_missing_sales_and_free_completed_orders_are_distinct(restaurant, period):
    assert_totals(calculate_dashboard_summary(restaurant, period, []), 0, "0.00")
    assert_totals(
        calculate_dashboard_summary(restaurant, period, [(order(), item(price="-0.00"), 1)]),
        1, "0.00",
    )


def test_excludes_other_restaurants_cancelled_open_and_out_of_period_orders(restaurant, period):
    rows = [
        (order(status="open", completed=None), None, None),
        (order(2, status="cancelled"), item(2, order_id=2, price="99.00"), 1),
        (order(3, completed="2026-01-16T08:00:00+00:00"), None, None),
        (order(4, completed="2026-01-15T07:59:59.999999+00:00"), None, None),
        # Another restaurant's unknown completion cannot invalidate this restaurant.
        (order(5, restaurant_id=2, completed=None), None, None),
    ]
    assert_totals(calculate_dashboard_summary(restaurant, period, rows), 0, "0.00")


@pytest.mark.parametrize(("completion", "count"), [
    ("2026-01-15T07:59:59.999999+00:00", 0),
    ("2026-01-15T08:00:00+00:00", 1),
    ("2026-01-16T07:59:59.999999+00:00", 1),
    ("2026-01-16T08:00:00+00:00", 0),
])
def test_local_day_boundaries_are_inclusive_then_exclusive(restaurant, period, completion, count):
    result = calculate_dashboard_summary(restaurant, period, [(order(completed=completion), item(), 1)])
    assert_totals(result, count, "4.00" if count else "0.00")


@pytest.mark.parametrize(("day", "completions"), [
    ("2026-03-08", [
        "2026-03-08T07:59:59.999999+00:00", "2026-03-08T08:00:00+00:00",
        "2026-03-09T06:59:59.999999+00:00", "2026-03-09T07:00:00+00:00",
    ]),
    ("2026-11-01", [
        "2026-11-01T06:59:59.999999+00:00", "2026-11-01T07:00:00+00:00",
        "2026-11-02T07:59:59.999999+00:00", "2026-11-02T08:00:00+00:00",
    ]),
])
def test_dst_days_use_23_and_25_hour_local_windows(restaurant, day, completions):
    window = DashboardSummaryQuery(start_date=day, end_date=day)
    rows = [(order(i, completed=stamp), item(i, order_id=i), 1) for i, stamp in enumerate(completions, 1)]
    assert_totals(calculate_dashboard_summary(restaurant, window, rows), 2, "8.00")


def test_both_repeated_fall_back_hours_count_as_distinct_completed_orders(restaurant):
    period = DashboardSummaryQuery(start_date="2026-11-01", end_date="2026-11-01")
    rows = [
        (order(1, completed="2026-11-01T08:30:00+00:00"), item(1), 1),
        (order(2, completed="2026-11-01T09:30:00+00:00"), item(2, order_id=2), 1),
    ]
    assert_totals(calculate_dashboard_summary(restaurant, period, rows), 2, "8.00")


def test_completion_day_not_creation_day_and_fractional_offset_timezone(restaurant):
    restaurant.timezone = "Asia/Kathmandu"
    period = DashboardSummaryQuery(start_date="2026-01-16", end_date="2026-01-16")
    rows = [(order(completed="2026-01-15T18:15:00+00:00"), item(), 1)]
    assert_totals(calculate_dashboard_summary(restaurant, period, rows), 1, "4.00")


def test_multi_day_inclusive_range_uses_completion_instant_not_host_timezone(restaurant):
    period = DashboardSummaryQuery(start_date="2026-01-15", end_date="2026-01-16")
    rows = [(order(completed="2026-01-17T13:44:59.999999+05:45"), item(), 1)]
    assert_totals(calculate_dashboard_summary(restaurant, period, rows), 1, "4.00")


@pytest.mark.parametrize("precision", [6, 28, 50])
def test_large_aggregate_and_cent_arithmetic_are_independent_of_caller_context(restaurant, period, precision):
    # Two maximum-quantity lines at maximum captured price; independently calculated cents.
    rows = [
        (order(), item(1, quantity=2147483647, price="99999999.99"), 1),
        (order(), item(2, quantity=2147483647, price="99999999.99"), 1),
        (order(), item(3, price="0.01"), 1),
    ]
    with localcontext() as caller:
        caller.prec = precision
        caller.traps[Inexact] = True
        caller.clear_flags()
        before = (caller.prec, caller.traps.copy(), caller.flags.copy())
        result = calculate_dashboard_summary(restaurant, period, rows)
        assert_totals(result, 1, "429496729357050327.07")
        assert (caller.prec, caller.traps, caller.flags) == before


def test_current_menu_price_and_active_flag_do_not_replace_historical_price(restaurant, period):
    menu = MenuItem(id=1, restaurant_id=1, name="Bowl", category="main", price=Decimal("12.00"), is_active=True)
    rows = [(order(), item(quantity=2, price="11.50"), menu.restaurant_id)]
    before = calculate_dashboard_summary(restaurant, period, rows)
    menu.price, menu.is_active = Decimal("100.00"), False
    after = calculate_dashboard_summary(restaurant, period, rows)
    assert before == after
    assert_totals(after, 1, "23.00")


def test_unknown_completion_time_fails_even_for_a_requested_period_without_other_sales(restaurant):
    period = DashboardSummaryQuery(start_date="2030-01-01", end_date="2030-01-01")
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [(order(completed=None), item(), 1)])


def test_naive_completion_and_unrepresentable_local_date_fail(restaurant, period):
    saved_order = order()
    saved_order.completed_at = datetime(2026, 1, 15, 18, 30)
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [(saved_order, item(), 1)])
    saved_order.completed_at = datetime.min.replace(tzinfo=timezone.utc)
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [(saved_order, item(), 1)])


@pytest.mark.parametrize("menu_restaurant_id", [None, 2, True, "1"])
def test_missing_or_wrong_menu_ownership_fails_without_partial_totals(restaurant, period, menu_restaurant_id):
    rows = [(order(), item(1), 1), (order(), item(2), menu_restaurant_id)]
    with pytest.raises(DashboardSummaryConsistencyError) as error:
        calculate_dashboard_summary(restaurant, period, rows)
    assert str(error.value) == ""


@pytest.mark.parametrize(("field", "value"), [
    ("restaurant_id", 2), ("order_id", 2),
    ("quantity", 0), ("quantity", -1), ("quantity", True), ("quantity", 2147483648),
    ("sale_price", Decimal("-0.01")), ("sale_price", Decimal("0.001")),
    ("sale_price", Decimal("100000000.00")), ("sale_price", Decimal("NaN")),
    ("sale_price", Decimal("Infinity")), ("sale_price", 4.0),
])
def test_invalid_qualifying_line_fails_without_silent_filtering(restaurant, period, field, value):
    bad = item(2)
    setattr(bad, field, value)
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [(order(), item(), 1), (order(), bad, 1)])


def test_empty_completed_order_and_duplicate_item_rows_fail(restaurant, period):
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [(order(), None, None)])
    row = (order(), item(), 1)
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [row, row])


@pytest.mark.parametrize(("field", "value"), [
    ("id", 0), ("currency", "usd"), ("timezone", "Unknown/Zone"),
])
def test_invalid_restaurant_context_fails_even_without_sales(restaurant, period, field, value):
    setattr(restaurant, field, value)
    with pytest.raises(DashboardSummaryConsistencyError):
        calculate_dashboard_summary(restaurant, period, [])


def test_calculation_preserves_all_loaded_input_attributes(restaurant, period):
    saved_order, saved_item = order(), item()
    inputs = [restaurant, saved_order, saved_item]
    before = [{k: v for k, v in vars(row).items() if k != "_sa_instance_state"} for row in inputs]
    before_period = period.model_dump()
    calculate_dashboard_summary(restaurant, period, [(saved_order, saved_item, 1)])
    after = [{k: v for k, v in vars(row).items() if k != "_sa_instance_state"} for row in inputs]
    assert before == after
    assert period.model_dump() == before_period
