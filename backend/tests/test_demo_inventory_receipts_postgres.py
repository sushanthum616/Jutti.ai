"""Demo receipt route against an empty, migrated scratch PostgreSQL DB.

Reuses the dashboard summary's guarded fixture (seeded synthetic data, real
get_db sessions, cleanup). Mirrors the invoice delivery contract's "done when".
"""

from uuid import uuid4

from sqlalchemy import select
from test_dashboard_summary_postgres import dashboard_db, snapshot  # noqa: F401

from app.models import Ingredient, Inventory
from app.open_takeaway_ledger import open_restaurant_ledger


def target(db):
    with db.factory() as session:
        return session.execute(
            select(Inventory.ingredient_id, Inventory.quantity_on_hand, Ingredient.unit)
            .join(Ingredient, Ingredient.id == Inventory.ingredient_id)
            .where(Inventory.restaurant_id == db.restaurant_id).order_by(Inventory.ingredient_id)
        ).first()


def on_hand(db, ingredient_id):
    with db.factory() as session:
        return session.scalar(select(Inventory.quantity_on_hand)
                              .where(Inventory.ingredient_id == ingredient_id))


def body(unit, quantity="30000.0000"):
    return {"idempotency_key": str(uuid4()), "quantity": quantity, "unit": unit,
            "reason": "Invoice test (read by the assistant, approved by the manager)"}


def test_unopened_ledger_is_refused_and_nothing_changes(dashboard_db):  # noqa: F811
    db = dashboard_db
    stock = target(db)
    before = snapshot(db.engine)
    response = db.client.post(
        f"/api/v1/restaurants/{db.restaurant_id}/ingredients/{stock.ingredient_id}/inventory/receipts",
        json=body(stock.unit))
    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "stock_not_initialized"}}
    # Rows are unchanged; the refused claim may still advance an id sequence.
    assert snapshot(db.engine)[0] == before[0]
    assert db.engine.pool.checkedout() == 0


def test_receipt_adds_stock_once_and_retry_returns_the_original(dashboard_db):  # noqa: F811
    db = dashboard_db
    open_restaurant_ledger(db.engine, db.restaurant_id)
    stock = target(db)
    path = f"/api/v1/restaurants/{db.restaurant_id}/ingredients/{stock.ingredient_id}/inventory/receipts"
    request = body(stock.unit)

    first = db.client.post(path, json=request)
    assert first.status_code == 201
    assert first.json()["quantity_received"] == "30000.0000"
    assert first.json()["replayed"] is False
    assert on_hand(db, stock.ingredient_id) == stock.quantity_on_hand + 30000

    again = db.client.post(path, json=request)
    assert again.status_code == 201
    assert again.json() == {**first.json(), "replayed": True}
    assert on_hand(db, stock.ingredient_id) == stock.quantity_on_hand + 30000

    changed = db.client.post(path, json={**request, "quantity": "1.0000"})
    assert changed.status_code == 409
    assert changed.json() == {"detail": {"code": "idempotency_conflict"}}
    assert db.engine.pool.checkedout() == 0


def test_wrong_unit_and_other_restaurants_ingredient_are_refused(dashboard_db):  # noqa: F811
    db = dashboard_db
    open_restaurant_ledger(db.engine, db.restaurant_id)
    stock = target(db)
    wrong_unit = db.client.post(
        f"/api/v1/restaurants/{db.restaurant_id}/ingredients/{stock.ingredient_id}/inventory/receipts",
        json=body("kilograms" if stock.unit != "kilograms" else "grams"))
    assert wrong_unit.json() == {"detail": {"code": "unit_mismatch"}}
    other = db.client.post(
        f"/api/v1/restaurants/{db.restaurant_id + 1000}/ingredients/{stock.ingredient_id}/inventory/receipts",
        json=body(stock.unit))
    assert other.status_code == 404
    assert on_hand(db, stock.ingredient_id) == stock.quantity_on_hand
