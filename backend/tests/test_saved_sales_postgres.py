"""Actual scoped/snapshot SQL and signed HTTP on the guarded disposable database."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import delete, insert, text, update
from sqlalchemy.orm import Session

from app.models import MenuItem, Order, OrderItem, Restaurant, User
from app.services import saved_sales as service
from app.schemas.saved_sales import SavedSalesQuery
from test_current_user_api_postgres import http_boundary, signed_access, signing_keys
from test_current_user_postgres import db as resolver_db, database_snapshot, record_sql

QUERY = {"start_date": "2026-01-15", "end_date": "2026-01-15"}


@pytest.fixture
def sales_db(resolver_db):
    engine = resolver_db["engine"]
    first, second = resolver_db["restaurants"]
    order_ids = [100, 200, 300, 400, 500, 600, 700]
    try:
        with engine.begin() as conn:
            conn.execute(update(Restaurant).where(Restaurant.id == first).values(timezone="America/Los_Angeles"))
            conn.execute(update(User).where(User.id == resolver_db["users"]["staff"]).values(role="manager"))
            conn.execute(insert(MenuItem), [dict(id=1,restaurant_id=first,name="Synthetic bowl",category="Main",price=Decimal("99.00")), dict(id=2,restaurant_id=second,name="Other bowl",category="Main",price=Decimal("50.00"))])
            for identifier, owner, status, stamp in [
                (100, first, "completed", "2026-01-15T08:00:00+00:00"),
                (200, first, "completed", "2026-01-16T07:59:59+00:00"),
                (300, first, "completed", "2026-01-16T08:00:00+00:00"),
                (400, second, "completed", "2026-01-15T18:00:00+00:00"),
                (500, first, "open", None),
                (600, first, "completed", "2026-01-15T07:59:59+00:00"),
            ]:
                conn.execute(insert(Order).values(id=identifier,restaurant_id=owner,status=status,created_at=datetime(2026,1,1,tzinfo=timezone.utc),completed_at=datetime.fromisoformat(stamp) if stamp else None))
            conn.execute(insert(OrderItem), [
                dict(id=1000,restaurant_id=first,order_id=100,menu_item_id=1,quantity=2,sale_price=Decimal("11.50")),
                dict(id=1001,restaurant_id=first,order_id=100,menu_item_id=1,quantity=1,sale_price=Decimal("4.00")),
                *[dict(id=i+1000,restaurant_id=second if i==400 else first,order_id=i,menu_item_id=2 if i==400 else 1,quantity=1,sale_price=Decimal("3.00")) for i in [200,300,400,600]],
            ])
        yield resolver_db
    finally:
        with engine.begin() as conn:
            conn.execute(delete(OrderItem).where(OrderItem.order_id.in_(order_ids)))
            conn.execute(delete(Order).where(Order.id.in_(order_ids)))
            conn.execute(delete(MenuItem).where(MenuItem.id.in_([1,2])))


def read(db, query=QUERY):
    with Session(db["engine"]) as session:
        return service.get_saved_sales_summary(session, db["restaurants"][0], SavedSalesQuery(**query))


def test_actual_bounded_query_exact_local_sales_and_read_only_session(sales_db):
    engine = sales_db["engine"]
    before = database_snapshot(engine)
    with record_sql(engine) as sql:
        result = read(sales_db)
    assert result.completed_order_count == 2 and result.sales_revenue == Decimal("30.00")
    assert result.calculation_basis == "saved_completed_order_items" and result.source_coverage == "not_established"
    assert all(statement.lstrip().upper().startswith(("SELECT ", "SET ")) for statement in sql)
    joined = next(statement for statement in sql if "LEFT OUTER JOIN order_items" in statement)
    assert "LIMIT" in joined and "orders.completed_at >=" in joined and "orders.completed_at <" in joined
    assert database_snapshot(engine) == before and engine.pool.checkedout() == 0


def test_unknown_completion_even_outside_requested_dates_is_not_silently_zero(sales_db):
    first, second = sales_db["restaurants"]
    with sales_db["engine"].begin() as conn:
        conn.execute(insert(Order).values(id=700, restaurant_id=second, status="completed", completed_at=None))
    assert read(sales_db).sales_revenue == Decimal("30.00")  # Foreign corruption is isolated.
    with sales_db["engine"].begin() as conn:
        conn.execute(update(Order).where(Order.id == 700).values(restaurant_id=first))
    with pytest.raises(service.DashboardSummaryConsistencyError):
        read(sales_db, {"start_date":"2030-01-01", "end_date":"2030-01-01"})


def test_metadata_and_sales_share_snapshot_despite_concurrent_committed_change(sales_db, monkeypatch):
    original = service.get_restaurant_by_id
    first = sales_db["restaurants"][0]

    def changing(session, restaurant_id):
        result = original(session, restaurant_id)
        with sales_db["engine"].begin() as conn:
            conn.execute(update(Restaurant).where(Restaurant.id == first).values(currency="EUR"))
            conn.execute(update(OrderItem).where(OrderItem.id == 1000).values(sale_price=Decimal("50.00")))
        return result

    with monkeypatch.context() as patch:
        patch.setattr(service, "get_restaurant_by_id", changing)
        old = read(sales_db)
    new = read(sales_db)
    assert (old.currency, old.sales_revenue) == ("USD", Decimal("30.00"))
    assert (new.currency, new.sales_revenue) == ("EUR", Decimal("107.00"))
    assert sales_db["engine"].pool.checkedout() == 0


def test_signed_http_isolates_accounts_and_refuses_partial_over_capacity(sales_db, signing_keys, monkeypatch):
    first, second = sales_db["restaurants"]
    for label, own, foreign in [("owner",first,second), ("staff",second,first)]:
        identity = sales_db["identities"][label]
        headers = {"Authorization":"Bearer " + signed_access(signing_keys[0], identity)}
        with http_boundary(sales_db, signing_keys, issuer=identity.issuer) as boundary:
            path = f"/api/v1/restaurants/{own}/sales/saved-summary"
            before = database_snapshot(sales_db["engine"])
            result = boundary.client.get(path, params=QUERY, headers=headers)
            assert result.status_code == 200 and result.json()["restaurant_id"] == own
            denied = boundary.client.get(f"/api/v1/restaurants/{foreign}/sales/saved-summary", params=QUERY, headers=headers)
            assert denied.status_code == 403
            assert database_snapshot(sales_db["engine"]) == before
            assert not any(name in {"commit","flush"} for name,_ in boundary.events)
            with monkeypatch.context() as patch:
                patch.setattr(service,"MAX_SALES_ROWS", 1)
                refused = boundary.client.get(path, params=QUERY, headers=headers)
                if own == first:
                    assert refused.status_code == 503
                    assert set(refused.json()) == {"detail"}
            assert boundary.client.get(path, params=QUERY, headers=headers).status_code == 200


def test_real_statement_timeout_is_sanitized_and_next_request_recovers(sales_db, signing_keys, monkeypatch, caplog):
    identity = sales_db["identities"]["owner"]
    headers = {"Authorization":"Bearer " + signed_access(signing_keys[0],identity)}
    path = f"/api/v1/restaurants/{sales_db['restaurants'][0]}/sales/saved-summary"

    def slow(session, *args, **kwargs):
        session.execute(text("SET LOCAL statement_timeout = '20ms'"))
        session.execute(text("SELECT pg_sleep(0.1)"))
        raise AssertionError("The deliberate statement must time out")

    with http_boundary(sales_db, signing_keys) as boundary:
        before = database_snapshot(sales_db["engine"])
        with monkeypatch.context() as patch:
            patch.setattr(service,"get_saved_sales_rows",slow)
            response = boundary.client.get(path, params=QUERY, headers=headers)
        assert response.status_code == 503 and response.json() == {"detail":"Saved sales summary unavailable."}
        assert "pg_sleep" not in response.text + caplog.text
        assert boundary.client.get(path, params=QUERY, headers=headers).status_code == 200
        assert sales_db["engine"].pool.checkedout() == 0
        assert database_snapshot(sales_db["engine"]) == before
