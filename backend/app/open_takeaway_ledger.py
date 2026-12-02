"""Open the stock ledger for the takeaway demo (development data only).

The takeaway loader saves stock balances without any ledger history, so every
ingredient reads as ``uninitialized`` and the receipt service refuses receipts
(``stock_not_initialized``). This records one opening per ingredient at its
saved ``quantity_on_hand``, by that restaurant's active manager, through the
existing ``record_inventory_opening_batch`` service. Balances are not changed.

Re-running is safe: ingredients that already have ledger history are skipped,
and each opening's idempotency key is derived from the restaurant and
ingredient ids.

    cd backend && ../.venv/bin/python -m app.open_takeaway_ledger
"""

import argparse
from dataclasses import dataclass
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import exists, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Ingredient, Inventory, InventoryMovement, Restaurant, User
from app.schemas.inventory_opening import (
    MAX_OPENING_BATCH_ITEMS,
    InventoryOpeningBatchRequest,
    InventoryOpeningRequest,
)
from app.services.inventory_opening import record_inventory_opening_batch

KEY_NAMESPACE = uuid5(NAMESPACE_URL, "restropilot:takeaway-demo:ledger-opening")
REASON = "Takeaway demo setup: opening at the loaded demo stock (development data)"
TAKEAWAY_PREFIX = "Takeaway R"


@dataclass(frozen=True)
class OpeningSummary:
    restaurant_id: int
    opened: int
    already_open: int


def opening_key(restaurant_id: int, ingredient_id: int) -> UUID:
    return uuid5(KEY_NAMESPACE, f"opening:{restaurant_id}:{ingredient_id}")


def _manager_id(session: Session, restaurant_id: int) -> int:
    actor = session.scalar(
        select(User.id)
        .where(User.restaurant_id == restaurant_id, User.is_active.is_(True),
               User.role.in_(("owner", "manager")))
        .order_by(User.id).limit(1)
    )
    if actor is None:
        raise RuntimeError(f"restaurant {restaurant_id} has no active owner or manager")
    return actor


def open_restaurant_ledger(engine: Engine, restaurant_id: int) -> OpeningSummary:
    """Open every not-yet-opened ingredient balance of one restaurant."""
    has_history = exists().where(InventoryMovement.ingredient_id == Inventory.ingredient_id)
    with Session(engine) as session:
        actor = _manager_id(session, restaurant_id)
        rows = session.execute(
            select(Inventory.ingredient_id, Inventory.quantity_on_hand,
                   Inventory.updated_at, Ingredient.unit, has_history.label("opened"))
            .join(Ingredient, Ingredient.id == Inventory.ingredient_id)
            .where(Inventory.restaurant_id == restaurant_id)
            .order_by(Inventory.ingredient_id)
        ).all()
    pending = [
        InventoryOpeningRequest(
            ingredient_id=row.ingredient_id,
            idempotency_key=opening_key(restaurant_id, row.ingredient_id),
            expected_quantity_on_hand=row.quantity_on_hand,
            expected_unit=row.unit,
            expected_updated_at=row.updated_at,
            reason=REASON,
        )
        for row in rows if not row.opened
    ]
    for start in range(0, len(pending), MAX_OPENING_BATCH_ITEMS):
        # The service needs a fresh session per call and owns its transaction.
        with Session(engine) as session:
            record_inventory_opening_batch(
                session, restaurant_id, actor,
                InventoryOpeningBatchRequest(items=pending[start:start + MAX_OPENING_BATCH_ITEMS]),
            )
    return OpeningSummary(restaurant_id, opened=len(pending), already_open=len(rows) - len(pending))


def takeaway_restaurant_ids(engine: Engine) -> list[int]:
    with Session(engine) as session:
        return list(session.scalars(
            select(Restaurant.id)
            .where(Restaurant.name.startswith(TAKEAWAY_PREFIX, autoescape=True))
            .order_by(Restaurant.id)
        ))


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)

    from app.core.database import engine

    if (engine.url.get_backend_name() != "postgresql"
            or engine.url.host not in {"localhost", "127.0.0.1", "::1"}):
        print("Refused: only local PostgreSQL is supported.")
        return 1
    restaurant_ids = takeaway_restaurant_ids(engine)
    if not restaurant_ids:
        print("Refused: no takeaway demo restaurants found. Load the takeaway history first.")
        return 1
    for restaurant_id in restaurant_ids:
        summary = open_restaurant_ledger(engine, restaurant_id)
        print(f"restaurant {restaurant_id}: opened {summary.opened}, "
              f"already open {summary.already_open}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
