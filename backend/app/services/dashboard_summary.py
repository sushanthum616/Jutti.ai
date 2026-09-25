"""Read-only dashboard calculations over already-loaded order/item rows."""

from collections.abc import Iterable
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import Order, OrderItem, Restaurant
from app.repositories.dashboard_summary import get_dashboard_order_rows
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import (
    DashboardSummaryQuery,
    DashboardSummaryRead,
    OrderItemRead,
    OrderRead,
)


class DashboardSummaryConsistencyError(Exception):
    """Stored data cannot produce a complete, trustworthy sales summary."""


def calculate_dashboard_summary(
    restaurant: Restaurant,
    period: DashboardSummaryQuery,
    rows: Iterable[tuple[Order, OrderItem | None, int | None]],
) -> DashboardSummaryRead:
    """Consume full order/item rows with the joined menu restaurant ID.

    The caller must supply all completed orders for this restaurant, including
    orders with null completion times, and every item of qualifying orders.
    Outer joins must preserve missing items/menu links. No queries occur here.
    """
    try:
        summary_context = DashboardSummaryRead(
            restaurant_id=restaurant.id,
            currency=restaurant.currency,
            timezone=restaurant.timezone,
            **period.model_dump(),
            completed_order_count=0,
            sales_revenue=Decimal("0"),
        )
        reporting_zone = ZoneInfo(summary_context.timezone)
        order_ids: set[int] = set()
        item_ids: set[int] = set()
        # Signed 32-bit item IDs/quantities and Numeric(10, 2) prices bound the
        # aggregate to fewer than 30 significant digits. Use independent precision
        # with headroom and fail if any arithmetic would actually lose digits.
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            revenue = Decimal("0")
            for order, item, menu_restaurant_id in rows:
                if order.restaurant_id != restaurant.id:
                    continue
                saved_order = OrderRead.model_validate(order)
                if saved_order.status != "completed":
                    continue
                if saved_order.completed_at is None:
                    raise DashboardSummaryConsistencyError()
                local_date = saved_order.completed_at.astimezone(reporting_zone).date()
                if not period.start_date <= local_date <= period.end_date:
                    continue
                if item is None:
                    raise DashboardSummaryConsistencyError()
                saved_item = OrderItemRead.model_validate(item)
                if (
                    saved_item.order_id != saved_order.id
                    or saved_item.restaurant_id != restaurant.id
                    or type(menu_restaurant_id) is not int
                    or menu_restaurant_id != restaurant.id
                    or saved_item.id in item_ids
                ):
                    raise DashboardSummaryConsistencyError()
                item_ids.add(saved_item.id)
                order_ids.add(saved_order.id)
                revenue += saved_item.quantity * saved_item.sale_price

            return DashboardSummaryRead(
                **{
                    **summary_context.model_dump(),
                    "completed_order_count": len(order_ids),
                    "sales_revenue": revenue,
                }
            )
    except (ValidationError, ValueError, OverflowError, DecimalException):
        # The router can later map this to one safe error without exposing rows.
        raise DashboardSummaryConsistencyError() from None


def get_dashboard_summary(
    session: Session, restaurant_id: int, period: DashboardSummaryQuery
) -> DashboardSummaryRead | None:
    """Return None only for a missing restaurant; preserve read/consistency errors."""
    with session.no_autoflush:
        restaurant = get_restaurant_by_id(session, restaurant_id)
        if restaurant is None:
            return None
        rows = get_dashboard_order_rows(session, restaurant_id)
        return calculate_dashboard_summary(restaurant, period, rows)
