"""Opt-in daily sales checks against an empty, migrated scratch PostgreSQL DB.

Reuses the dashboard summary's guarded fixture (seeded synthetic data, real
get_db sessions, cleanup), so both reports read exactly the same rows.
"""

from datetime import datetime, timezone

from app.models import MenuItem
from sqlalchemy import select
from test_dashboard_summary_postgres import (  # noqa: F401
    add_sale,
    dashboard_db,
    snapshot,
)

RANGE = {"start_date": "2026-01-14", "end_date": "2026-01-16"}


def test_days_match_the_summary_on_real_postgres_and_write_nothing(dashboard_db):  # noqa: F811
    db = dashboard_db
    with db.factory.begin() as session:
        menu_id = session.scalar(select(MenuItem.id).where(MenuItem.restaurant_id == db.restaurant_id))
        # 23:30 local on Jan 16 (07:30 UTC on Jan 17) still belongs to Jan 16.
        add_sale(session, db.restaurant_id, menu_id, datetime(2026, 1, 17, 7, 30, tzinfo=timezone.utc), "8.25", 2)
    before = snapshot(db.engine)

    daily = db.client.get(f"/api/v1/restaurants/{db.restaurant_id}/sales/daily", params=RANGE)
    summary = db.client.get(f"/api/v1/restaurants/{db.restaurant_id}/dashboard/summary", params=RANGE)

    assert daily.status_code == summary.status_code == 200
    days = daily.json()["days"]
    assert [d["date"] for d in days] == ["2026-01-14", "2026-01-15", "2026-01-16"]
    assert days[2] == {"date": "2026-01-16", "completed_order_count": 1, "sales_revenue": "16.50"}
    assert sum(d["completed_order_count"] for d in days) == summary.json()["completed_order_count"]
    total = sum(float(d["sales_revenue"]) for d in days)
    assert f"{total:.2f}" == summary.json()["sales_revenue"]
    assert snapshot(db.engine) == before
    assert db.engine.pool.checkedout() == 0
