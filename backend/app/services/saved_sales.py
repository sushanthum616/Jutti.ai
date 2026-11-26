"""Own a bounded, read-only PostgreSQL snapshot for saved-sales calculations."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.repositories.restaurants import get_restaurant_by_id
from app.repositories.saved_sales import get_saved_sales_rows, incomplete_completed_order
from app.schemas.order import OrderIdentifier, OrderRead
from app.schemas.saved_sales import SavedSalesQuery, SavedSalesSummaryRead
from app.services.dashboard_summary import (
    DashboardSummaryConsistencyError, calculate_dashboard_summary,
)

MAX_SALES_ROWS = 10_000


class SavedSalesError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def candidate_window(period: SavedSalesQuery):
    # Every valid UTC offset has magnitude <24h. This conservative envelope
    # avoids assuming IANA local midnights always exist or are unambiguous.
    try:
        start = datetime.combine(period.start_date, time.min, timezone.utc) - timedelta(days=1)
        end = datetime.combine(period.end_date, time.min, timezone.utc) + timedelta(days=2)
        return start, end
    except (ValueError, OverflowError):
        raise SavedSalesError("invalid_period") from None


def build_saved_sales_summary(restaurant_id, restaurant, period, rows):
    if restaurant is None or type(restaurant.id) is not int or restaurant.id != restaurant_id:
        raise SavedSalesError("inconsistent_snapshot")
    if len(rows) > MAX_SALES_ROWS:
        raise SavedSalesError("capacity_exceeded")
    for order, _, _ in rows:
        saved = OrderRead.model_validate(order)
        if saved.restaurant_id != restaurant_id or saved.status != "completed":
            raise DashboardSummaryConsistencyError()
    calculated = calculate_dashboard_summary(restaurant, period, rows)
    return SavedSalesSummaryRead(**calculated.model_dump())


def get_saved_sales_summary(session: Session, restaurant_id: int,
                             period: SavedSalesQuery) -> SavedSalesSummaryRead:
    restaurant_id = TypeAdapter(OrderIdentifier).validate_python(restaurant_id)
    period = SavedSalesQuery.model_validate(period)
    start, end = candidate_window(period)
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise SavedSalesError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine) or bind.dialect.name != "postgresql":
        raise SavedSalesError("postgresql_engine_required")
    try:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        session.execute(text("SET TRANSACTION READ ONLY"))
        session.execute(text("SET LOCAL statement_timeout = '5s'"))
        session.execute(text("SET LOCAL lock_timeout = '1s'"))
        with session.no_autoflush:
            restaurant = get_restaurant_by_id(session, restaurant_id)
            if restaurant is None or type(restaurant.id) is not int or restaurant.id != restaurant_id:
                raise SavedSalesError("inconsistent_snapshot")
            # Validate currency/timezone even if the selected window has no rows.
            SavedSalesSummaryRead(
                restaurant_id=restaurant_id, currency=restaurant.currency,
                timezone=restaurant.timezone, **period.model_dump(),
                completed_order_count=0, sales_revenue=Decimal("0"),
            )
            if incomplete_completed_order(session, restaurant_id):
                raise DashboardSummaryConsistencyError()
            rows = get_saved_sales_rows(session, restaurant_id, start, end, row_limit=MAX_SALES_ROWS)
            return build_saved_sales_summary(restaurant_id, restaurant, period, rows)
    finally:
        session.rollback()
