# RestroPilot database schema

## Scope and source of truth

This is the technical reference for the nine implemented MVP tables at initial
Alembic revision `21719c1643d3` (no parent revision). It complements the approved
[core data model](core-data-model.md); it does not expand that design or certify
the state of any running database.

Implementation sources:

- [SQLAlchemy model package](../backend/app/models/__init__.py) and its exported models.
- [Initial migration](../backend/alembic/versions/21719c1643d3_create_initial_schema.py).
- [Alembic environment](../backend/alembic/env.py), which imports `Base` through `app.models`.
- [Connection/session configuration](../backend/app/core/database.py) and
  [application settings](../backend/app/core/config.py).
- [Synthetic seed guide](../backend/SEEDING.md).

The initial schema contains **9 primary keys, 15 foreign keys, 3 composite unique
constraints and 8 check constraints**. Alembic manages its own `alembic_version`
table; it is migration metadata and is not a tenth domain entity.

## Reading the dictionary

- PostgreSQL types below are compiled from the SQLAlchemy mappings. Python uses
  `int`, `str`, `bool`, `Decimal`, `datetime` and `date` as appropriate; nullable
  mappings use `| None`.
- `Nullable: No` means `NOT NULL`. It does not reject empty strings.
- `None` in a default column means no explicit default is configured. Nullable
  columns may still store SQL `NULL` when omitted.
- Every `id` is an integer primary key generated using PostgreSQL's sequence-backed
  integer autoincrement behavior. IDs need not be consecutive or identical across
  independently seeded databases.
- A database insert default applies when a value is omitted. A SQLAlchemy insert
  default is applied by SQLAlchemy when no value is supplied; it does not add a
  default to arbitrary SQL clients.
- `NUMERIC(p, s)` uses `p` total decimal digits and `s` fractional digits. Monetary
  values and ingredient quantities use Python `Decimal`, not floating point.
- Monetary values use the owning restaurant's currency. Ingredient cost is per
  canonical unit; recipe requirements and inventory quantities use that same unit.
  Unit conversion and currency conversion are not implemented by the schema.
- Instants use `TIMESTAMP WITH TIME ZONE` (`DateTime(timezone=True)` in SQLAlchemy).
  The application convention is UTC-aware instants with restaurant-local reporting.
  PostgreSQL stores the instant, not the original named timezone; display depends
  on the connection timezone. `now()` is the transaction's current timestamp.

## Entity relationship diagram

The diagram shows keys and actual foreign-key cardinalities. The dictionaries
below include every field. Dashed connectors denote non-identifying relationships:
each child has its own primary key.

```mermaid
erDiagram
    direction TB
    restaurants ||..o{ users : restaurant_id
    restaurants ||..o{ menu_items : restaurant_id
    restaurants ||..o{ ingredients : restaurant_id
    restaurants ||..o{ recipe_items : restaurant_id
    restaurants ||..o{ inventory : restaurant_id
    restaurants ||..o{ orders : restaurant_id
    restaurants ||..o{ order_items : restaurant_id
    restaurants ||..o{ expenses : restaurant_id
    menu_items ||..o{ recipe_items : menu_item_id
    ingredients ||..o{ recipe_items : ingredient_id
    ingredients ||..o{ inventory : ingredient_id
    users |o..o{ orders : recorded_by_user_id
    users |o..o{ expenses : recorded_by_user_id
    orders ||..o{ order_items : order_id
    menu_items ||..o{ order_items : menu_item_id
    restaurants {
        int id PK
    }
    users {
        int id PK
        int restaurant_id FK
    }
    menu_items {
        int id PK
        int restaurant_id FK
    }
    ingredients {
        int id PK
        int restaurant_id FK
    }
    recipe_items {
        int id PK
        int restaurant_id FK
        int menu_item_id FK
        int ingredient_id FK
    }
    inventory {
        int id PK
        int restaurant_id FK
        int ingredient_id FK
    }
    orders {
        int id PK
        int restaurant_id FK
        int recorded_by_user_id FK
    }
    order_items {
        int id PK
        int restaurant_id FK
        int order_id FK
        int menu_item_id FK
    }
    expenses {
        int id PK
        int restaurant_id FK
        int recorded_by_user_id FK
    }
```

Cardinality notes:

- Every non-null foreign key requires exactly one referenced parent. A user
  reference on an order or expense can be absent.
- The intended inventory rule is at most one balance per restaurant/ingredient
  pair. The diagram uses zero-to-many from ingredient to inventory because
  `ingredient_id` alone is not unique and restaurant consistency is not enforced
  across these separate foreign keys.
- An order is intended to contain at least one line. The database permits zero
  lines; future order creation logic must save an order and its initial items in
  one transaction. Therefore the physical diagram shows zero-to-many lines.

## Table dictionaries

### 1. `restaurants`

Restaurant identity, currency and reporting timezone. The MVP serves one restaurant; the schema permits more than one.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `name` | `VARCHAR(150)` | No | None | None | Restaurant display name. |
| `currency` | `VARCHAR(3)` | No | None | None | Currency code for restaurant monetary values, such as USD. |
| `timezone` | `VARCHAR(64)` | No | None | None | Reporting timezone identifier, such as America/Los_Angeles. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` | None | Restaurant record creation instant. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

No additional check or unique constraints are configured.

### 2. `users`

People associated with a restaurant. This table is a domain foundation; it does not implement authentication or authorization.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `name` | `VARCHAR(150)` | No | None | None | User display name. |
| `email` | `VARCHAR(255)` | No | None | None | Email identifier; unique only within the restaurant. |
| `role` | `VARCHAR(50)` | No | None | None | Role label; allowed values are not constrained by an enum or check. |
| `is_active` | `BOOLEAN` | No | `true` | `True` | Whether the user is active. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` | None | User record creation instant. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `uq_users_restaurant_id_email`: `UNIQUE (restaurant_id, email)`.

### 3. `menu_items`

Items offered for sale, including the current unit price and availability flag.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `name` | `VARCHAR(150)` | No | None | None | Menu item display name. |
| `category` | `VARCHAR(100)` | No | None | None | Menu grouping, such as main or side. |
| `price` | `NUMERIC(10, 2)` | No | None | None | Current unit selling price in the restaurant currency. |
| `is_active` | `BOOLEAN` | No | `true` | `True` | Whether the item is currently offered. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_menu_items_price_nonnegative`: `price >= 0`.

### 4. `ingredients`

Canonical ingredient units and current unit costs used by recipes and inventory.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `name` | `VARCHAR(150)` | No | None | None | Ingredient display name. |
| `unit` | `VARCHAR(50)` | No | None | None | Canonical unit for recipe and stock quantities, such as grams. |
| `unit_cost` | `NUMERIC(12, 4)` | No | None | None | Current cost in restaurant currency per one canonical ingredient unit. |
| `is_active` | `BOOLEAN` | No | `true` | `True` | Whether the ingredient is active. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_ingredients_unit_cost_nonnegative`: `unit_cost >= 0`.

`unit_cost` is the current MVP cost value. Supplier/purchase price history is outside this schema.

### 5. `recipe_items`

Recipe components: the amount of one ingredient needed for one unit of a menu item.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `menu_item_id` | `INTEGER` | No | None | None | Referenced menu item. FK -> `menu_items.id`. |
| `ingredient_id` | `INTEGER` | No | None | None | Referenced ingredient. FK -> `ingredients.id`. |
| `quantity_required` | `NUMERIC(12, 4)` | No | None | None | Positive canonical ingredient quantity needed for one menu item unit. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_recipe_items_quantity_required_positive`: `quantity_required > 0`.
- `uq_recipe_items_restaurant_menu_item_ingredient`: `UNIQUE (restaurant_id, menu_item_id, ingredient_id)`.

### 6. `inventory`

Current ingredient balances. The table name is singular; this is not an inventory movement ledger.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `ingredient_id` | `INTEGER` | No | None | None | Referenced ingredient. FK -> `ingredients.id`. |
| `quantity_on_hand` | `NUMERIC(12, 4)` | No | `0` | `Decimal('0')` | Current quantity in the referenced ingredient canonical unit. |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` | None | Balance update instant; SQLAlchemy update behavior is described below. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_inventory_quantity_on_hand_nonnegative`: `quantity_on_hand >= 0`.
- `uq_inventory_restaurant_ingredient`: `UNIQUE (restaurant_id, ingredient_id)`.

`updated_at` additionally has SQLAlchemy `onupdate=func.now()`. SQLAlchemy supplies this expression on an update when no explicit value is provided. It is not a PostgreSQL trigger and does not cover arbitrary SQL updates. Inventory balances are not automatically changed by orders or expenses.

### 7. `orders`

Order state, timestamps and optional recording user. Line items are stored separately.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `status` | `VARCHAR(20)` | No | `open` | `'open'` | Order state: open, completed or cancelled. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` | None | Instant the order was recorded. |
| `completed_at` | `TIMESTAMP WITH TIME ZONE` | Yes | None | None | Completion instant; may be absent. Status/timestamp consistency is not enforced by a check. |
| `recorded_by_user_id` | `INTEGER` | Yes | None | None | Optional recording user. FK -> `users.id`. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_orders_status`: `status IN ('open', 'completed', 'cancelled')`.

### 8. `order_items`

Menu item quantities and unit sale prices captured for an order.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `order_id` | `INTEGER` | No | None | None | Referenced order. FK -> `orders.id`. |
| `menu_item_id` | `INTEGER` | No | None | None | Referenced menu item. FK -> `menu_items.id`. |
| `quantity` | `INTEGER` | No | None | None | Positive integer number of menu item units sold. |
| `sale_price` | `NUMERIC(10, 2)` | No | None | None | Captured unit sale price in restaurant currency; not the line total. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_order_items_quantity_positive`: `quantity > 0`.
- `ck_order_items_sale_price_nonnegative`: `sale_price >= 0`.

The intended line total is `quantity * sale_price`; no line total or order total column is stored. The captured price is separate from the current menu price, but the schema does not make historical prices immutable. Duplicate menu item lines within an order are permitted.

### 9. `expenses`

Restaurant operating expenses. An expense does not automatically change inventory.

| Field | PostgreSQL type | Nullable | Database insert default | SQLAlchemy insert default | Meaning / reference |
| --- | --- | --- | --- | --- | --- |
| `id` | `INTEGER` | No | Generated PK | None | Record identifier; primary key. |
| `restaurant_id` | `INTEGER` | No | None | None | Owning restaurant. FK -> `restaurants.id`. |
| `category` | `VARCHAR(100)` | No | None | None | Operating expense grouping, such as utilities. |
| `amount` | `NUMERIC(12, 2)` | No | None | None | Positive expense amount in restaurant currency. |
| `incurred_on` | `DATE` | No | None | None | Calendar date the expense occurred; no time or timezone component. |
| `description` | `VARCHAR(500)` | No | None | None | Expense explanation. |
| `recorded_by_user_id` | `INTEGER` | Yes | None | None | Optional recording user. FK -> `users.id`. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` | None | Expense record creation instant. |

**Keys and validation:** primary key on `id`; foreign keys are listed above.

- `ck_expenses_amount_positive`: `amount > 0`.

## Enforcement boundaries

These are implementation limits, not additional features or permission to change
the schema:

- There are no SQLAlchemy `relationship()` mappings. Foreign-key references exist;
  ORM navigation properties have not been added.
- Independent foreign keys verify parent existence, but do not guarantee that a
  referenced menu item, ingredient, user or order belongs to the same restaurant
  as the child record. The seed uses consistent links; general restaurant-consistency
  validation remains separate application work.
- The schema does not enforce exactly one restaurant, nonempty strings, email
  syntax/case normalization, valid currency/timezone identifiers, a unit vocabulary,
  or role/category vocabularies. These fields have length/nullability restrictions
  only, except for the documented scoped email uniqueness.
- Order status has a database check, but allowed state transitions, nonempty orders,
  and consistency/order of creation and completion timestamps are not enforced.
- Inactive flags support retaining historical references. No automatic soft-delete
  workflow is implemented, and no foreign key specifies cascading deletion or
  `SET NULL`. PostgreSQL's default `NO ACTION` applies: referenced parents cannot
  simply be deleted while dependent rows still reference them.
- There are no explicitly declared application indexes beyond the indexes
  PostgreSQL creates for primary-key and unique constraints. Foreign keys do not
  themselves define additional indexes in these models/migration.
- Forecasting, agent records, stock movements, payroll, reservations, customers,
  suppliers and purchasing are outside this nine-entity schema.

## Migration and maintenance notes

Initial creation order is `restaurants`, `ingredients`, `menu_items`, `users`,
`expenses`, `inventory`, `orders`, `recipe_items`, then `order_items`. Parents exist
before dependent tables. The migration's downgrade drops these in reverse order;
it is destructive and is not a data backup or restore mechanism.

The database connection and sessions stay in `app/core/database.py`; settings load
the root `.env`. This reference intentionally contains no connection strings or
secret values. Schema evolution belongs in Alembic, not startup `create_all()` calls.

Keep this document aligned with approved model and migration changes. Runtime
verification and milestone status belong in the progress tracker. This document
alone does not claim API integration, deployment, review or merge completion.
