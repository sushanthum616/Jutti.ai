"""Sales per menu item for the development-data demo.

Same rules as the dashboard summary (app.services.dashboard_summary): completed
orders counted on their completion date in the restaurant's timezone, revenue =
saved quantity x captured sale price in exact Decimal, and any inconsistent
stored row fails the whole report. Range totals cover every item, so they always
equal the summary for the same range; tests check this.

Registered only in the legacy development app, for the labelled takeaway demo.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuItem, Order, OrderItem, Restaurant
from app.repositories.dashboard_summary import get_dashboard_order_rows
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import OrderItemRead, OrderRead
from app.schemas.item_sales import ItemSales, ItemSalesQuery, ItemSalesRead
from app.services.dashboard_summary import DashboardSummaryConsistencyError


class ItemSalesConsistencyError(DashboardSummaryConsistencyError):
    """Stored data cannot produce complete, trustworthy item sales."""


def qualifying_lines(
    restaurant: Restaurant,
    period: ItemSalesQuery,
    rows: Iterable[tuple[Order, OrderItem | None, int | None]],
):
    """Yield (order id, item) for each line the dashboard summary would count."""
    zone = ZoneInfo(restaurant.timezone)
    item_ids: set[int] = set()
    for order, item, menu_restaurant_id in rows:
        if order.restaurant_id != restaurant.id:
            continue
        saved_order = OrderRead.model_validate(order)
        if saved_order.status != "completed":
            continue
        if saved_order.completed_at is None:
            raise ItemSalesConsistencyError()
        local_date = saved_order.completed_at.astimezone(zone).date()
        if not period.start_date <= local_date <= period.end_date:
            continue
        if item is None:
            raise ItemSalesConsistencyError()
        saved_item = OrderItemRead.model_validate(item)
        if (
            saved_item.order_id != saved_order.id
            or saved_item.restaurant_id != restaurant.id
            or type(menu_restaurant_id) is not int
            or menu_restaurant_id != restaurant.id
            or saved_item.id in item_ids
        ):
            raise ItemSalesConsistencyError()
        item_ids.add(saved_item.id)
        yield saved_order.id, saved_item


def calculate_item_sales(
    restaurant: Restaurant,
    period: ItemSalesQuery,
    rows: Iterable[tuple[Order, OrderItem | None, int | None]],
    names: Mapping[int, str],
) -> ItemSalesRead:
    """names maps this restaurant's menu item IDs to their saved names. No queries."""
    try:
        units: dict[int, int] = defaultdict(int)
        revenue: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
        orders: dict[int, set[int]] = defaultdict(set)
        all_orders: set[int] = set()
        total = Decimal("0")
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            for order_id, line in qualifying_lines(restaurant, period, rows):
                amount = line.quantity * line.sale_price
                units[line.menu_item_id] += line.quantity
                revenue[line.menu_item_id] += amount
                orders[line.menu_item_id].add(order_id)
                all_orders.add(order_id)
                total += amount

            if any(menu_id not in names for menu_id in units):
                raise ItemSalesConsistencyError()
            ranked = sorted(units, key=lambda m: (-units[m], -revenue[m], m))
            return ItemSalesRead(
                restaurant_id=restaurant.id,
                currency=restaurant.currency,
                timezone=restaurant.timezone,
                **period.model_dump(),
                completed_order_count=len(all_orders),
                sales_revenue=total,
                items_sold=len(units),
                items=[
                    ItemSales(
                        menu_item_id=m,
                        name=names[m],
                        units_sold=units[m],
                        order_count=len(orders[m]),
                        sales_revenue=revenue[m],
                    )
                    for m in ranked[: period.limit]
                ],
            )
    except (ValidationError, ValueError, OverflowError, DecimalException, KeyError):
        raise ItemSalesConsistencyError() from None


def get_item_sales(
    session: Session, restaurant_id: int, period: ItemSalesQuery
) -> ItemSalesRead | None:
    """Return None only for a missing restaurant; preserve read/consistency errors."""
    with session.no_autoflush:
        restaurant = get_restaurant_by_id(session, restaurant_id)
        if restaurant is None:
            return None
        rows = get_dashboard_order_rows(session, restaurant_id)
        # Iterate rows explicitly: dict(result) would treat the Result as a mapping.
        names = {
            menu_id: name
            for menu_id, name in session.execute(
                select(MenuItem.id, MenuItem.name).where(MenuItem.restaurant_id == restaurant_id)
            )
        }
        return calculate_item_sales(restaurant, period, rows, names)
