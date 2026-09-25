"""Database-free query-shape and orchestration checks, not PostgreSQL execution."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.models import Order, OrderItem, Restaurant
from app.repositories.dashboard_summary import get_dashboard_order_rows
from app.schemas import DashboardSummaryQuery
from app.services.dashboard_summary import (
    DashboardSummaryConsistencyError,
    get_dashboard_summary,
)


class ReadSession:
    """Only the read surface is available; unexpected write methods fail."""

    def __init__(self, restaurant, rows=(), failure=None):
        self.restaurant = restaurant
        self.rows = list(rows)
        self.failure = failure
        self.statements = []
        self.lookups = []
        self.autoflush_disabled = False

    @property
    @contextmanager
    def no_autoflush(self):
        self.autoflush_disabled = True
        try:
            yield
        finally:
            self.autoflush_disabled = False

    def get(self, model, identifier):
        assert self.autoflush_disabled
        assert model is Restaurant
        self.lookups.append(identifier)
        if self.failure == "lookup":
            raise SQLAlchemyError("simulated lookup failure")
        return self.restaurant

    def execute(self, statement):
        assert self.autoflush_disabled
        self.statements.append(statement)
        if self.failure == "rows":
            raise SQLAlchemyError("simulated row-read failure")
        return iter(self.rows)


@pytest.fixture
def restaurant():
    return Restaurant(id=1, name="Synthetic", currency="USD", timezone="America/Los_Angeles")


@pytest.fixture
def period():
    return DashboardSummaryQuery(start_date="2026-01-15", end_date="2026-01-15")


def saved_order(identifier=1, completed=True):
    return Order(
        id=identifier, restaurant_id=1, status="completed",
        created_at=datetime(2026, 1, 15, 18, tzinfo=timezone.utc),
        completed_at=datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc) if completed else None,
        recorded_by_user_id=None,
    )


def saved_item(identifier=1, order_id=1, price="11.50", quantity=2):
    return OrderItem(
        id=identifier, restaurant_id=1, order_id=order_id, menu_item_id=1,
        quantity=quantity, sale_price=Decimal(price),
    )


@pytest.mark.parametrize("restaurant_id", [1, 2, 2147483647])
def test_query_keeps_parent_scope_without_hiding_invalid_child_rows(restaurant, restaurant_id):
    session = ReadSession(restaurant)
    with session.no_autoflush:
        assert get_dashboard_order_rows(session, restaurant_id) == []
    assert len(session.statements) == 1
    statement = session.statements[0]
    assert statement.is_select
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = " ".join(str(compiled).split())
    # Compilation cannot prove runtime results. It guards against join/filter
    # changes that would hide the corruption cases the calculator must reject.
    assert "LEFT OUTER JOIN order_items ON order_items.order_id = orders.id" in sql
    assert "LEFT OUTER JOIN menu_items ON menu_items.id = order_items.menu_item_id" in sql
    filters = sql.split(" WHERE ", 1)[1].split(" ORDER BY ", 1)[0]
    assert "orders.restaurant_id =" in filters and "orders.status =" in filters
    assert set(compiled.params.values()) == {restaurant_id, "completed"}
    assert "order_items." not in filters and "menu_items." not in filters
    assert "completed_at" not in filters
    assert "GROUP BY" not in sql and "DISTINCT" not in sql and "LIMIT" not in sql
    assert sql.endswith("ORDER BY orders.id, order_items.id")


def test_repository_returns_every_supplied_row_including_missing_links(restaurant):
    first = saved_order()
    second = saved_order(2, completed=False)
    third = saved_order(3)
    wrong_tenant = saved_item(3, order_id=3)
    wrong_tenant.restaurant_id = 2
    rows = [
        (first, saved_item(), 1),
        (first, saved_item(2), None),
        (second, None, None),
        (third, wrong_tenant, 2),
    ]
    session = ReadSession(restaurant, rows)
    with session.no_autoflush:
        result = get_dashboard_order_rows(session, 1)
    assert result == rows
    assert all(actual[0] is original[0] and actual[1] is original[1]
               for actual, original in zip(result, rows))


def test_missing_restaurant_short_circuits_without_summary_query(period):
    session = ReadSession(None)
    assert get_dashboard_summary(session, 99, period) is None
    assert session.lookups == [99]
    assert session.statements == []
    assert session.autoflush_disabled is False


def test_existing_restaurant_without_completed_orders_returns_context_and_zero(restaurant, period):
    session = ReadSession(restaurant)
    summary = get_dashboard_summary(session, 1, period)
    assert summary is not None
    assert summary.model_dump(mode="json") == {
        "restaurant_id": 1, "currency": "USD", "timezone": "America/Los_Angeles",
        "start_date": "2026-01-15", "end_date": "2026-01-15",
        "completed_order_count": 0, "sales_revenue": "0.00",
    }
    assert session.lookups == [1]
    assert len(session.statements) == 1
    assert session.autoflush_disabled is False


def test_service_uses_real_repository_and_calculator_without_per_order_queries(restaurant, period):
    first, second = saved_order(), saved_order(2)
    rows = [
        (first, saved_item(), 1),
        (first, saved_item(2, price="4.00", quantity=1), 1),
        (second, saved_item(3, order_id=2, price="0.10", quantity=3), 1),
    ]
    session = ReadSession(restaurant, rows)
    before = [
        {key: value for key, value in vars(record).items() if key != "_sa_instance_state"}
        for record in [restaurant, first, second, *(row[1] for row in rows)]
    ]
    result = get_dashboard_summary(session, 1, period)
    assert result.completed_order_count == 2
    assert result.model_dump(mode="json")["sales_revenue"] == "27.30"
    assert len(session.lookups) == len(session.statements) == 1
    after = [
        {key: value for key, value in vars(record).items() if key != "_sa_instance_state"}
        for record in [restaurant, first, second, *(row[1] for row in rows)]
    ]
    assert before == after


def test_service_keeps_date_selection_in_calculator(restaurant, period):
    outside = saved_order(2)
    outside.completed_at = datetime(2026, 1, 16, 8, tzinfo=timezone.utc)
    session = ReadSession(restaurant, [
        (saved_order(), saved_item(), 1),
        (outside, saved_item(2, order_id=2, price="99.00"), 1),
    ])
    result = get_dashboard_summary(session, 1, period)
    assert result.completed_order_count == 1
    assert result.model_dump(mode="json")["sales_revenue"] == "23.00"


@pytest.mark.parametrize("problem", [
    "missing_completion", "empty_order", "missing_menu", "wrong_menu_restaurant",
    "wrong_item_restaurant", "invalid_price", "duplicate_item",
])
def test_inconsistent_rows_propagate_failure_instead_of_partial_summary(restaurant, period, problem):
    first, second = saved_order(), saved_order(2)
    line, menu_restaurant = saved_item(2, order_id=2), 1
    if problem == "missing_completion":
        second.completed_at = None
    elif problem == "empty_order":
        line = None
    elif problem == "missing_menu":
        menu_restaurant = None
    elif problem == "wrong_menu_restaurant":
        menu_restaurant = 2
    elif problem == "wrong_item_restaurant":
        line.restaurant_id = 2
    elif problem == "invalid_price":
        line.sale_price = Decimal("-0.01")
    elif problem == "duplicate_item":
        line.id = 1
    session = ReadSession(restaurant, [(first, saved_item(), 1), (second, line, menu_restaurant)])
    with pytest.raises(DashboardSummaryConsistencyError) as error:
        get_dashboard_summary(session, 1, period)
    assert str(error.value) == ""
    assert session.autoflush_disabled is False


def test_null_completion_is_not_hidden_by_a_different_requested_period(restaurant):
    period = DashboardSummaryQuery(start_date="2030-01-01", end_date="2030-01-01")
    session = ReadSession(restaurant, [(saved_order(completed=False), saved_item(), 1)])
    with pytest.raises(DashboardSummaryConsistencyError):
        get_dashboard_summary(session, 1, period)


@pytest.mark.parametrize("failure", ["lookup", "rows"])
def test_database_errors_are_not_converted_to_missing_restaurants_or_zero_sales(restaurant, period, failure):
    session = ReadSession(restaurant, failure=failure)
    with pytest.raises(SQLAlchemyError):
        get_dashboard_summary(session, 1, period)
    assert session.autoflush_disabled is False
    assert len(session.statements) == (0 if failure == "lookup" else 1)
    # A new read can recover; no failed/zero result is cached in the service.
    recovered = get_dashboard_summary(ReadSession(restaurant), 1, period)
    assert recovered.completed_order_count == 0


def test_invalid_reporting_context_propagates_consistency_error(restaurant, period):
    restaurant.timezone = "Unknown/Zone"
    with pytest.raises(DashboardSummaryConsistencyError):
        get_dashboard_summary(ReadSession(restaurant), 1, period)
