"""Small, deterministic synthetic dataset. Run from backend: python -m app.seed.

Use only with an already migrated, local demonstration database. This is not
historical training data. Existing data is never updated or deleted.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import (
    Base, Expense, Ingredient, Inventory, MenuItem, Order, OrderItem,
    RecipeItem, Restaurant, User,
)


class SeedConflictError(Exception):
    """The database contains data other than the complete, unchanged demo."""


@dataclass(frozen=True)
class _Ref:
    key: str


def _demo_rows() -> list[tuple[type[Base], str, dict[str, Any]]]:
    """Parents precede children; references use generated IDs, never fixed IDs."""
    stamp = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)
    restaurant = {"restaurant_id": _Ref("restaurant")}
    active = {**restaurant, "is_active": True}
    recorded = {**restaurant, "recorded_by_user_id": _Ref("manager")}
    rows = [
        (Restaurant, "restaurant", {
            "name": "RestroPilot Demo (Synthetic)", "currency": "USD",
            "timezone": "America/Los_Angeles", "created_at": stamp,
        }),
        (User, "manager", {
            **active, "name": "Demo Manager", "email": "manager@example.test",
            "role": "manager", "created_at": stamp,
        }),
        (MenuItem, "bowl", {
            **active, "name": "Rice and Chickpea Bowl", "category": "main",
            "price": Decimal("12.00"),
        }),
        (MenuItem, "rice_side", {
            **active, "name": "Rice Side", "category": "side",
            "price": Decimal("4.00"),
        }),
    ]
    # All ingredient, recipe and stock quantities use grams.
    for key, name, cost in [
        ("rice", "Rice", "0.0030"),
        ("chickpeas", "Chickpeas", "0.0060"),
        ("tomato", "Tomato", "0.0040"),
    ]:
        rows.append((Ingredient, key, {
            **active, "name": name, "unit": "grams", "unit_cost": Decimal(cost),
        }))
    for menu, ingredient, quantity in [
        ("bowl", "rice", "150"), ("bowl", "chickpeas", "100"),
        ("bowl", "tomato", "50"), ("rice_side", "rice", "100"),
    ]:
        rows.append((RecipeItem, f"recipe_{menu}_{ingredient}", {
            **restaurant, "menu_item_id": _Ref(menu),
            "ingredient_id": _Ref(ingredient),
            "quantity_required": Decimal(quantity),
        }))
    # These are independent current balances, not a reconstructed stock ledger.
    for ingredient, quantity in [("rice", "5000"), ("chickpeas", "3000"), ("tomato", "2000")]:
        rows.append((Inventory, f"stock_{ingredient}", {
            **restaurant, "ingredient_id": _Ref(ingredient),
            "quantity_on_hand": Decimal(quantity), "updated_at": stamp,
        }))
    rows.extend([
        (Order, "completed_order", {
            **recorded, "status": "completed", "created_at": stamp,
            "completed_at": datetime(2026, 1, 15, 18, 30, tzinfo=timezone.utc),
        }),
        (Order, "open_order", {
            **restaurant, "recorded_by_user_id": None, "status": "open",
            "created_at": datetime(2026, 1, 15, 19, tzinfo=timezone.utc),
            "completed_at": None,
        }),
    ])
    for order, menu, quantity, price in [
        ("completed_order", "bowl", 2, "11.50"),
        ("completed_order", "rice_side", 1, "4.00"),
        ("open_order", "bowl", 1, "12.00"),
    ]:
        rows.append((OrderItem, f"line_{order}_{menu}", {
            **restaurant, "order_id": _Ref(order), "menu_item_id": _Ref(menu),
            "quantity": quantity, "sale_price": Decimal(price),
        }))
    for key, category, amount, description in [
        ("utilities", "utilities", "75.50", "Synthetic utilities expense"),
        ("maintenance", "maintenance", "40.00", "Synthetic maintenance expense"),
    ]:
        rows.append((Expense, key, {
            **recorded, "category": category, "amount": Decimal(amount),
            "incurred_on": date(2026, 1, 15), "description": description,
            "created_at": stamp,
        }))
    return rows


def seed_demo(session: Session) -> bool:
    """Insert once or verify an exact existing demo; caller owns the transaction.

    Returns True when inserted, False for an unchanged repeat. Raises on partial,
    altered or unrelated data. Let exceptions escape the transaction to roll back.
    """
    # Serialize concurrent invocations of this command within PostgreSQL.
    session.execute(text("SELECT pg_advisory_xact_lock(21719, 1643)"))
    rows = _demo_rows()
    expected = Counter(model for model, _, _ in rows)
    counts = {
        model: session.scalar(select(func.count()).select_from(model))
        for model in expected
    }
    insert = not any(counts.values())
    if not insert and counts != dict(expected):
        raise SeedConflictError("Demo seed refused: existing data does not match the demo.")

    ids: dict[str, int] = {}
    for model, key, fields in rows:
        values = {
            name: ids[value.key] if isinstance(value, _Ref) else value
            for name, value in fields.items()
        }
        if insert:
            record = model(**values)
            session.add(record)
            # No ORM relationships exist; flush parents before their dependents.
            session.flush()
        else:
            record = session.scalar(select(model).filter_by(**values))
            if record is None:
                raise SeedConflictError("Demo seed refused: existing demo data was changed.")
        ids[key] = record.id
    return insert


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        # Import lazily so metadata/tests can import this module without settings.
        from app.core.database import SessionLocal, engine

        if (
            engine.url.get_backend_name() != "postgresql"
            or engine.url.host not in {"localhost", "127.0.0.1", "::1"}
        ):
            print("Demo seed refused: only local PostgreSQL is supported.")
            return 1
        with SessionLocal.begin() as session:
            inserted = seed_demo(session)
        print("Synthetic demo inserted (21 records)." if inserted else "Synthetic demo already present; no changes.")
        return 0
    except SeedConflictError as exc:
        print(str(exc))
        return 1
    except Exception as exc:
        # Database exception messages can include credentials or SQL parameters.
        print(f"Demo seed failed: {type(exc).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
