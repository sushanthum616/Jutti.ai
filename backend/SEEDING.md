# Synthetic backend demo data

This small, fixed dataset is for local API development and demonstrations, not
forecasting training or real restaurant operations. It covers all nine MVP entities:

| Entity | Records |
| --- | ---: |
| Restaurant | 1 |
| User | 1 |
| MenuItem | 2 |
| Ingredient | 3 |
| RecipeItem | 4 |
| Inventory | 3 |
| Order | 2 |
| OrderItem | 3 |
| Expense | 2 |

The 21 records use a synthetic restaurant, an `example.test` email, USD, fixed
UTC timestamps on January 15, 2026, and Decimal quantities/prices. Ingredient,
recipe and inventory units are grams. Inventory balances are standalone current
balances; expenses and sample orders do not automatically consume stock. The
completed order captures historical sale prices; the second order remains open.

## Run when the local database is authorized for demo data

PostgreSQL must be running, the root `.env` must configure `DATABASE_URL`, and the
existing Alembic migration must already be applied. From `backend/`:

```sh
.venv/bin/python -B -m app.seed
```

This command writes data. It accepts only local PostgreSQL addresses and uses the
existing application session configuration. It does not apply migrations or create
tables. All inserts commit together; an error rolls back the transaction. PostgreSQL
allocates IDs normally, so IDs can differ between databases while demo values and
links remain reproducible. Rolled-back inserts may leave harmless sequence gaps.

- Empty application tables: insert the dataset.
- Complete, unchanged demo: verify it and make no changes.
- Partial, modified or unrelated data: exit unsuccessfully without overwriting it.

Run against a dedicated local demo database while other writers are stopped.
Concurrent seed commands are serialized with a transaction-scoped advisory lock.
There is intentionally no reset, delete, or overwrite option.

## Verification

The existing health test needs no database. Seed integration tests require a
separate local PostgreSQL database named `restropilot_seed_test_<suffix>` with the
existing migrations already applied and empty application tables. Supply its URL
through `RESTROPILOT_TEST_DATABASE_URL` in the environment; never print or commit it.
Do not point tests at the development database. Test transactions roll back data.
Database creation, migration application, and eventual scratch-database cleanup
must be explicitly scoped to that disposable database.

From `backend/`:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests -v
```

Without the test database variable, the six seed integration tests skip with a
reason. Checks cover linked demo records, repeatability, preservation of unrelated
or changed data, refusal of partial datasets, and rollback after a simulated error.
