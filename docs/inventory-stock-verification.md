# Inventory stock schema verification

## Scope and result

Verified on 2026-09-27 on `feature/inventory-stock-models`, after model commit
`dd0197a` and migration commit `f955607`.

Working milestone: **#2A — Inventory Intelligence**, project stage **Week 5**.
The model/migration checkpoint passed isolated PostgreSQL verification.
This does not complete inventory stock management or the overall milestone.

No development migration, stock activation, public write endpoint, authorization
implementation or automatic balance mutation was performed.

## Database isolation

- Existing local PostgreSQL 16 service: started without recreating its container or volume.
- Temporary database: `restropilot_seed_test_stock_0fb8528d3ef2`.
- Development database was inspected through read-only transactions.
- Development revision before and after: `21719c1643d3`.
- Development application records before and after: **21**.
- Development schema, records, revision and sequence state had identical fingerprints.
- Temporary database deletion was verified after testing.
- No downgrade was executed.

Development snapshot SHA-256 before and after:

`afd70511597b0fbebd8324ec178e3a18b9154aa7e8af2f97f05891364305732f`

The fingerprint is a comparison aid, not a database backup. No credentials or
development record contents are included here.

## Migration verification

In the temporary database only:

1. Applied the existing initial revision `21719c1643d3`.
2. Inserted the existing deterministic synthetic seed: 21 records.
3. Applied the stock revision `0278b1d6bd85`.
4. Confirmed all original application records and existing sequence states were unchanged.
5. Confirmed both new stock tables were empty: no fabricated opening or historical movements.
6. Compared PostgreSQL schema to SQLAlchemy metadata, including types and server defaults:
   **zero Alembic differences**.
7. Removed only the temporary synthetic records to run empty-database test fixtures.

All **11 application tables** were verified:

- restaurants
- users
- menu_items
- ingredients
- recipe_items
- inventory
- orders
- order_items
- expenses
- inventory_operations
- inventory_movements

The separate `alembic_version` table recorded `0278b1d6bd85`.

Alembic's schema comparison does not prove every CHECK expression by itself.
Offline migration tests compare the frozen constraint definitions against model
metadata; the PostgreSQL tests below exercise their enforcement.

## Automated checks

New opt-in suite: `backend/tests/test_inventory_stock_postgres.py`.

Verified behavior includes:

- Same-restaurant operation/user/order/reversal and movement references.
- Required operation fields and an explicit movement opening flag.
- Operation kind, fingerprint, nonblank reason and reference checks.
- Idempotency scoped to a restaurant.
- One consumption operation per order, even with a different idempotency key.
- One reversal per original operation; no self-reversal.
- One movement per operation/ingredient.
- One opening per restaurant/ingredient, including a valid zero opening.
- Opening deltas nonnegative; other deltas nonzero.
- Numeric overflow and NaN rejection; exact signed four-place quantities.
- An existing same-restaurant Inventory balance is required.
- Referenced operation/balance deletion is restricted.
- Database-generated timezone-aware operation timestamps.
- Inserting movements alone does not mutate Inventory.

Fixtures require a local PostgreSQL database named `restropilot_seed_test_*`,
the current Alembic head, and empty application tables. Each test rolls back its
synthetic records. Never point the suite at development data.

Commands run from `backend/`, with both database environment variables set
privately to the temporary database:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_stock_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Results:

- Stock PostgreSQL suite: **33 passed**.
- Full backend suite: **1,572 passed**, no failures or skips.
- Two existing dependency deprecation warnings: Starlette/httpx and AnyIO BlockingPortal.
- No dependencies, application models or migration files changed during verification.

Local execution artifacts were saved under
`/tmp/restropilot-stock-verification-q730r5md`; temporary files may disappear.

## Remaining work

This checkpoint verifies schema and constraint behavior. It does not implement
transactional stock services, trusted actor authorization, reconciliation,
idempotent service responses, concurrency handling or order completion.

Cross-table rules such as movement sign matching operation kind and ledger totals
matching Inventory remain future service responsibilities. PostgreSQL Numeric
storage may round excess fractional input; input precision validation remains
required. No opening balances were activated in development.

Next backend implementation task after the Git checkpoint: a guarded internal
opening-balance and reconciliation slice, with isolated database tests. Public
stock-write APIs remain unavailable until their authorization prerequisites are met.
