"""Daily sales for the development-data demo.

Applies exactly the dashboard summary's rules (app.services.dashboard_summary)
per restaurant-local day: only completed orders, counted on their completion
date in the restaurant's timezone, revenue = saved quantity x captured sale
price, exact Decimal arithmetic, and any inconsistent stored row fails the whole
report instead of being skipped. The days of a range always add up to the
summary for the same range (tests/test_daily_sales_service.py checks this).

Registered only in the legacy development app, for the labelled takeaway demo.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import Order, OrderItem, Restaurant
from app.repositories.dashboard_summary import get_dashboard_order_rows
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import DashboardSummaryQuery, OrderItemRead, OrderRead
from app.schemas.daily_sales import DailySalesDay, DailySalesRead
from app.services.dashboard_summary import DashboardSummaryConsistencyError


class DailySalesConsistencyError(DashboardSummaryConsistencyError):
    """Stored data cannot produce complete, trustworthy daily sales."""


def calculate_daily_sales(
    restaurant: Restaurant,
    period: DashboardSummaryQuery,
    rows: Iterable[tuple[Order, OrderItem | None, int | None]],
) -> DailySalesRead:
    """Same input contract as calculate_dashboard_summary; no queries occur here."""
    try:
        zone = ZoneInfo(restaurant.timezone)
        orders_by_day: dict[date, set[int]] = defaultdict(set)
        revenue_by_day: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))
        item_ids: set[int] = set()
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            for order, item, menu_restaurant_id in rows:
                if order.restaurant_id != restaurant.id:
                    continue
                saved_order = OrderRead.model_validate(order)
                if saved_order.status != "completed":
                    continue
                if saved_order.completed_at is None:
                    raise DailySalesConsistencyError()
                local_date = saved_order.completed_at.astimezone(zone).date()
                if not period.start_date <= local_date <= period.end_date:
                    continue
                if item is None:
                    raise DailySalesConsistencyError()
                saved_item = OrderItemRead.model_validate(item)
                if (
                    saved_item.order_id != saved_order.id
                    or saved_item.restaurant_id != restaurant.id
                    or type(menu_restaurant_id) is not int
                    or menu_restaurant_id != restaurant.id
                    or saved_item.id in item_ids
                ):
                    raise DailySalesConsistencyError()
                item_ids.add(saved_item.id)
                orders_by_day[local_date].add(saved_order.id)
                revenue_by_day[local_date] += saved_item.quantity * saved_item.sale_price

            span = (period.end_date - period.start_date).days + 1
            days = [
                DailySalesDay(
                    date=day,
                    completed_order_count=len(orders_by_day.get(day, ())),
                    sales_revenue=revenue_by_day.get(day, Decimal("0")),
                )
                for day in (period.start_date + timedelta(days=i) for i in range(span))
            ]
            return DailySalesRead(
                restaurant_id=restaurant.id,
                currency=restaurant.currency,
                timezone=restaurant.timezone,
                **period.model_dump(),
                days=days,
            )
    except (ValidationError, ValueError, OverflowError, DecimalException, KeyError):
        raise DailySalesConsistencyError() from None


def get_daily_sales(
    session: Session, restaurant_id: int, period: DashboardSummaryQuery
) -> DailySalesRead | None:
    """Return None only for a missing restaurant; preserve read/consistency errors."""
    with session.no_autoflush:
        restaurant = get_restaurant_by_id(session, restaurant_id)
        if restaurant is None:
            return None
        rows = get_dashboard_order_rows(session, restaurant_id)
        return calculate_daily_sales(restaurant, period, rows)
