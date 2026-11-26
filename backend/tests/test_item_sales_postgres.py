"""Opt-in item sales checks against an empty, migrated scratch PostgreSQL DB.

Reuses the dashboard summary's guarded fixture (seeded synthetic data, real
get_db sessions, cleanup), so both reports read exactly the same rows.
"""

from datetime import datetime, timezone

from app.models import MenuItem
from sqlalchemy import select
from test_dashboard_summary_postgres import (  # noqa: F401 (shared pytest fixture)
    add_sale,
    dashboard_db,
    snapshot,
)

RANGE = {"start_date": "2026-01-14", "end_date": "2026-01-16"}


def test_items_match_the_summary_on_real_postgres_and_write_nothing(dashboard_db):  # noqa: F811
    db = dashboard_db
    with db.factory.begin() as session:
        menu = session.execute(
            select(MenuItem.id, MenuItem.name)
            .where(MenuItem.restaurant_id == db.restaurant_id)
            .order_by(MenuItem.id)
        ).all()
        add_sale(session, db.restaurant_id, menu[-1].id,
                 datetime(2026, 1, 17, 7, 30, tzinfo=timezone.utc), "8.25", 5)
    before = snapshot(db.engine)

    items = db.client.get(f"/api/v1/restaurants/{db.restaurant_id}/sales/items", params=RANGE)
    summary = db.client.get(f"/api/v1/restaurants/{db.restaurant_id}/dashboard/summary", params=RANGE)

    assert items.status_code == summary.status_code == 200
    body = items.json()
    assert (body["completed_order_count"], body["sales_revenue"]) == (
        summary.json()["completed_order_count"], summary.json()["sales_revenue"])
    top = body["items"][0]
    assert (top["menu_item_id"], top["name"], top["units_sold"]) == (menu[-1].id, menu[-1].name, top["units_sold"])
    assert top["units_sold"] >= 5
    assert f"{sum(float(i['sales_revenue']) for i in body['items']):.2f}" == body["sales_revenue"]
    assert snapshot(db.engine) == before
    assert db.engine.pool.checkedout() == 0
