"""Real SQL + signed HTTP, only on the existing empty migrated scratch DB fixture."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, insert, update
from sqlalchemy.orm import Session

from app.models import Order, User
from app.services.saved_orders import get_saved_orders_page
from test_current_user_api_postgres import http_boundary, signed_access, signing_keys
from test_current_user_postgres import (
    OTHER_ISSUER, database_snapshot, db as resolver_db, record_sql,
)


@pytest.fixture
def saved_db(resolver_db):
    engine = resolver_db["engine"]
    first, second = resolver_db["restaurants"]
    stamp = datetime(2026, 1, 15, tzinfo=timezone.utc)
    owned_ids = (100, 200, 300, 400, 500, 600)
    try:
        with engine.begin() as connection:
            # The other restaurant's synthetic staff becomes a manager for this fixture.
            connection.execute(update(User).where(User.id == resolver_db["users"]["staff"])
                               .values(role="manager"))
            connection.execute(insert(Order), [
                dict(id=i, restaurant_id=first if i % 200 else second,
                     status="open", created_at=stamp - timedelta(days=i))
                for i in (100, 200, 300, 400, 500)
            ])
        yield resolver_db
    finally:
        with engine.begin() as connection:
            connection.execute(delete(Order).where(Order.id.in_(owned_ids)))


def test_keyset_sql_is_bounded_scoped_and_does_not_mutate_rows_or_sequences(saved_db):
    engine = saved_db["engine"]
    first, second = saved_db["restaurants"]
    before = database_snapshot(engine)
    with record_sql(engine) as sql, Session(engine) as session:
        page = get_saved_orders_page(session, first, limit=2)
        assert [order.id for order in page.orders] == [500, 300]
        assert page.next_before_order_id == 300
        last = get_saved_orders_page(session, first, limit=2, before_order_id=300)
        assert [order.id for order in last.orders] == [100] and last.next_before_order_id is None
        # The cursor may equal a foreign ID: no foreign-record existence lookup.
        foreign_boundary = get_saved_orders_page(session, first, limit=2, before_order_id=400)
        assert [order.id for order in foreign_boundary.orders] == [300, 100]
        assert [order.id for order in get_saved_orders_page(session, second).orders] == [400, 200]
    assert len(sql) == 4 and all(statement.lstrip().upper().startswith("SELECT ") for statement in sql)
    assert all("LIMIT" in statement and "orders.restaurant_id" in statement for statement in sql)
    assert database_snapshot(engine) == before


def test_newer_insert_between_pages_does_not_duplicate_or_shift_keyset(saved_db):
    engine = saved_db["engine"]
    first = saved_db["restaurants"][0]
    with Session(engine) as session:
        page = get_saved_orders_page(session, first, limit=1)
    with engine.begin() as connection:
        connection.execute(insert(Order).values(id=600, restaurant_id=first, status="open"))
    with Session(engine) as session:
        next_page = get_saved_orders_page(session, first, limit=2,
                                          before_order_id=page.next_before_order_id)
    assert page.orders[0].id == 500
    assert [order.id for order in next_page.orders] == [300, 100]
    assert next_page.next_before_order_id is None


def test_signed_http_reads_only_current_restaurant_and_rechecks_role(saved_db, signing_keys):
    first, second = saved_db["restaurants"]
    engine = saved_db["engine"]
    for label, issuer, own, foreign, expected in (
        ("owner", saved_db["identities"]["owner"].issuer, first, second, [500, 300, 100]),
        ("staff", OTHER_ISSUER, second, first, [400, 200]),
    ):
        token = signed_access(signing_keys[0], saved_db["identities"][label])
        headers = {"Authorization": "Bearer " + token}
        with http_boundary(saved_db, signing_keys, issuer=issuer) as boundary:
            before = database_snapshot(engine)
            with record_sql(engine) as statements:
                own_page = boundary.client.get(f"/api/v1/restaurants/{own}/orders/saved", headers=headers)
                foreign_page = boundary.client.get(f"/api/v1/restaurants/{foreign}/orders/saved", headers=headers)
            assert own_page.status_code == 200
            assert [row["id"] for row in own_page.json()["orders"]] == expected
            assert foreign_page.status_code == 403
            assert len(statements) == 3 and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
            assert database_snapshot(engine) == before
            assert engine.pool.checkedout() == 0
            assert not any(name in {"commit", "flush"} for name, _ in boundary.events)
            with engine.begin() as connection:
                connection.execute(update(User).where(User.id == saved_db["users"][label]).values(role="staff"))
            denied = boundary.client.get(f"/api/v1/restaurants/{own}/orders/saved", headers=headers)
            assert denied.status_code == 403
            assert denied.headers["cache-control"] == "no-store"
