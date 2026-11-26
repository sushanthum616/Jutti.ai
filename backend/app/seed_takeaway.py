"""LOCAL DEMO ONLY - load the cleaned Indian takeaway history into an empty local DB.

Run from backend/:  ../.venv/bin/python -B -m app.seed_takeaway [--display-end YYYY-MM-DD]

What it loads (replayed history, not live restaurant data):
- 2 restaurants (takeaway_r1, takeaway_r2), 1 demo manager each
- 550 menu items from the restaurants' own catalogues
- 33,055 orders / 194,001 order lines (2015-2019), every date shifted forward by
  whole weeks so the last source day (Sat 2019-08-03) shows as Sat 2026-12-05, the
  demo expo day (override with --display-end; it must be a Saturday).
  Weekdays are preserved. Source has no completion time or status, so each order
  is stored as completed at its recorded order time.
- Illustrative demo recipes (data/demo/recipe-table-v1) for the 39 forecast items,
  ingredients with ONS 2019 retail prices where priced (unpriced = 0, see README),
  and the illustrative stock snapshot (data/demo/stock-snapshot-v1).

Assumptions (demo choices): currency USD and timezone America/Los_Angeles. The
source files do not state a currency, so sale prices keep their source numbers and
are labelled USD; recorded local order times are treated as Pacific time. ONS
ingredient prices (GBP) are converted at the 2019 average rate, 1 GBP = 1.2772 USD.
Exact duplicate source lines are kept, as in v2/v3.

Refuses to run unless DATABASE_URL is local PostgreSQL and every loaded table is
empty. Everything is inserted in one transaction. There is no delete/reset option.
"""

import argparse
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select, text

from app.models import (
    Ingredient, Inventory, MenuItem, Order, OrderItem, RecipeItem, Restaurant, User,
)

REPO = Path(__file__).resolve().parents[2]
# _pandas_note: pandas comes from the ML requirements, not the backend's. It is
# imported only when loading, so importing this module (and its tests) needs no pandas.
SOURCE = REPO / "ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset"
RECIPES = REPO / "data/demo/recipe-table-v1"
STOCK = REPO / "data/demo/stock-snapshot-v1/stock_on_hand.csv"
SOURCE_END = date(2019, 8, 3)  # a Saturday
DISPLAY_END = date(2026, 12, 5)  # Sat 5 Dec 2026, demo expo day
TZ = "America/Los_Angeles"
CURRENCY = "USD"
GBP_TO_USD_2019 = Decimal("1.2772")  # 2019 annual average exchange rate
RESTAURANTS = {
    "takeaway_r1": "Takeaway R1 (replayed 2015-2019 history)",
    "takeaway_r2": "Takeaway R2 (replayed 2015-2019 history)",
}
TABLES = [Restaurant, User, MenuItem, Order, OrderItem, Ingredient, RecipeItem, Inventory]


def shift_days(display_end=DISPLAY_END):
    days = (display_end - SOURCE_END).days
    if days % 7:
        raise ValueError("Date shift must be whole weeks: display end must be a Saturday")
    return days


def build_frames(display_end=DISPLAY_END):
    import pandas as pd  # see _pandas_note above

    orders = pd.read_csv(
        SOURCE / "restaurant_orders_clean.csv",
        usecols=["restaurant_key", "order_key", "order_datetime", "menu_item_key",
                 "quantity", "order_unit_price"],
        dtype={"order_unit_price": str},
    )
    products = pd.read_csv(SOURCE / "restaurant_products_clean.csv",
                           dtype={"catalog_unit_price": str})
    when = pd.to_datetime(orders["order_datetime"]) + pd.Timedelta(days=shift_days(display_end))
    orders["at"] = when.dt.tz_localize(TZ, ambiguous=False, nonexistent="shift_forward")
    return orders, products


def insert(conn, model, rows):
    if rows:
        conn.execute(model.__table__.insert(), rows)


def load(session, display_end=DISPLAY_END):
    session.execute(text("SELECT pg_advisory_xact_lock(21719, 2026)"))
    for model in TABLES:
        if session.scalar(select(func.count()).select_from(model)):
            raise RuntimeError(f"Refused: table {model.__tablename__} is not empty")
    import pandas as pd  # see _pandas_note above

    orders, products = build_frames(display_end)
    first = orders.groupby("restaurant_key")["at"].min()
    conn = session.connection()

    rest_id, user_id = {}, {}
    for i, (key, name) in enumerate(RESTAURANTS.items(), start=1):
        rest_id[key] = i
        user_id[key] = i
    insert(conn, Restaurant, [
        {"id": rest_id[k], "name": n, "currency": CURRENCY, "timezone": TZ,
         "created_at": first[k].to_pydatetime()} for k, n in RESTAURANTS.items()])
    insert(conn, User, [
        {"id": user_id[k], "restaurant_id": rest_id[k], "name": f"Demo Manager {k[-2:].upper()}",
         "email": f"manager-{k[-2:]}@example.test", "role": "manager", "is_active": True,
         "created_at": first[k].to_pydatetime()} for k in RESTAURANTS])

    # Catalogue price is a reference price; historical sale prices live on order lines.
    menu_id, menu_rows = {}, []
    for i, p in enumerate(products.itertuples(index=False), start=1):
        menu_id[(p.restaurant_key, p.menu_item_key)] = i
        price = p.catalog_unit_price if isinstance(p.catalog_unit_price, str) else "0"
        menu_rows.append({"id": i, "restaurant_id": rest_id[p.restaurant_key],
                          "name": p.item_name, "category": "takeaway",
                          "price": Decimal(price), "is_active": True})
    insert(conn, MenuItem, menu_rows)

    heads = orders.drop_duplicates("order_key")
    order_id = {k: i for i, k in enumerate(heads["order_key"], start=1)}
    insert(conn, Order, [
        {"id": order_id[o.order_key], "restaurant_id": rest_id[o.restaurant_key],
         "status": "completed", "created_at": o.at.to_pydatetime(),
         "completed_at": o.at.to_pydatetime(), "recorded_by_user_id": user_id[o.restaurant_key]}
        for o in heads.itertuples(index=False)])
    lines = [
        {"id": i, "restaurant_id": rest_id[o.restaurant_key], "order_id": order_id[o.order_key],
         "menu_item_id": menu_id[(o.restaurant_key, o.menu_item_key)],
         "quantity": int(o.quantity), "sale_price": Decimal(o.order_unit_price)}
        for i, o in enumerate(orders.itertuples(index=False), start=1)]
    for start in range(0, len(lines), 20000):
        insert(conn, OrderItem, lines[start:start + 20000])

    ingredients = pd.read_csv(RECIPES / "ingredients.csv")
    prices = pd.read_csv(RECIPES / "ingredient_prices.csv").set_index("ingredient_key")
    stock = pd.read_csv(STOCK)
    ing_id, ing_rows, inv_rows = {}, [], []
    for s in stock.itertuples(index=False):
        ing = ingredients.set_index("ingredient_key").loc[s.ingredient_key]
        per_g = (Decimal(str(prices.loc[s.ingredient_key, "price_gbp_per_kg"]))
                 * GBP_TO_USD_2019 / 1000
                 if s.ingredient_key in prices.index else Decimal("0"))
        i = len(ing_rows) + 1
        ing_id[(s.restaurant_key, s.ingredient_key)] = i
        ing_rows.append({"id": i, "restaurant_id": rest_id[s.restaurant_key], "name": ing["name"],
                         "unit": "grams", "unit_cost": per_g.quantize(Decimal("0.0001")),
                         "is_active": True})
        inv_rows.append({"id": i, "restaurant_id": rest_id[s.restaurant_key], "ingredient_id": i,
                         "quantity_on_hand": Decimal(str(s.quantity_on_hand))})
    insert(conn, Ingredient, ing_rows)
    insert(conn, Inventory, inv_rows)

    mapping = pd.read_csv(RECIPES / "menu_item_mapping.csv")
    recipes = pd.read_csv(RECIPES / "recipes.csv")
    rec_rows = []
    for m in mapping.merge(recipes, on="dish_key").itertuples(index=False):
        rec_rows.append({"id": len(rec_rows) + 1, "restaurant_id": rest_id[m.restaurant_key],
                         "menu_item_id": menu_id[(m.restaurant_key, m.menu_item_key)],
                         "ingredient_id": ing_id[(m.restaurant_key, m.ingredient_key)],
                         "quantity_required": Decimal(str(m.quantity_per_portion))})
    insert(conn, RecipeItem, rec_rows)

    # Explicit IDs were used; move each sequence past them for later API inserts.
    for model in TABLES:
        session.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{model.__tablename__}', 'id'), "
            f"(SELECT MAX(id) FROM {model.__tablename__}))"))
    return {m.__tablename__: session.scalar(select(func.count()).select_from(m)) for m in TABLES}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Load the takeaway demo history.")
    parser.add_argument("--display-end", type=date.fromisoformat, default=DISPLAY_END,
                        help="date the last replayed day shows as (a Saturday)")
    display_end = parser.parse_args(argv).display_end
    shift_days(display_end)  # fail fast on a non-Saturday

    from app.core.database import SessionLocal, engine

    if (engine.url.get_backend_name() != "postgresql"
            or engine.url.host not in {"localhost", "127.0.0.1", "::1"}):
        print("Refused: only local PostgreSQL is supported.")
        return 1
    with SessionLocal.begin() as session:
        counts = load(session, display_end)
    for table, n in counts.items():
        print(f"{table:14} {n:>8,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
