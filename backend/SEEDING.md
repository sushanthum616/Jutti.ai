# Backend datasets

| Use | Dataset |
| --- | --- |
| Local development, manual testing, the agent, the frontend and the expo demo | **Replayed takeaway history** (`app.seed_takeaway`, below) |
| Automated backend tests in CI | Synthetic seed (`app.seed`), loaded by the tests themselves |

Load the takeaway history into your local database; you don't need the synthetic
seed by hand. The synthetic seed stays because about ten PostgreSQL test files in
`backend/tests` assert its exact values, and CI can't use the takeaway history: the
cleaned dataset is gitignored until redistribution rights are confirmed.

## Quick setup (one command)

From the repository root, with PostgreSQL running and `DATABASE_URL` in `.env`
pointing at a local database:

```sh
.venv/bin/python scripts/setup_takeaway_demo.py --source <folder with the takeaway CSVs>
```

It cleans the source data (first run only), migrates the database, loads the
takeaway history, builds the v3 forecast, sales report and readiness check,
exports the Forecasts page file, and checks that the database's last-7-days
totals match the ML report. Steps already done are skipped, so it is safe to run
again. If your database still has the old Jan 15 seed or other data, it stops and
explains; add `--recreate-db` to drop and recreate that local database. Use
`--rebuild-ml` to redo the ML outputs (old ones are moved aside, not deleted).
Install packages first if it asks: `pip install -r backend/requirements.txt -r ml/requirements.txt`.

For the demo frontend, also set `VITE_DEMO_SALES_DETAIL=true` so the dashboard shows
the daily sales chart and top dishes (see `frontend/README.md`).

The manual steps are below.

## Synthetic seed (backend test fixture)

This small, fixed dataset backs the backend's PostgreSQL tests. It is not for
forecasting, demos or manual testing (use the takeaway history). It covers all nine
MVP entities:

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

### Run when the local database is authorized for demo data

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

### Verification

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

## Replayed takeaway history (default local dataset)

`app.seed_takeaway` fills an **empty, dedicated local** database with the cleaned
Indian takeaway history, so dashboards, the Assistant and forecasts can be shown on
years of realistic orders. It is replayed public history, not live restaurant data,
and is for local demos only. Keep it in its own database, separate from the small
synthetic dataset above.

| Table | Rows |
| --- | ---: |
| restaurants | 2 |
| users | 2 |
| menu_items | 550 |
| orders | 33,055 |
| order_items | 194,001 |
| ingredients | 53 |
| recipe_items | 192 |
| inventory | 53 |

Demo choices, documented in the module docstring:

- Every date is shifted forward by whole weeks (weekdays preserved) so the last
  source day, Sat 2019-08-03, shows as Sat 2026-12-05 (the demo expo day). Pass
  `--display-end YYYY-MM-DD` (a Saturday) to end on another date, and generate the
  ML demo outputs with the same `--display-end` so their dates line up.
- The source does not state a currency. Prices keep their source numbers and are
  labelled USD; recorded order times are treated as `America/Los_Angeles`.
- Each order is stored as completed at its order time (the source has no status).
- Recipes, ingredients and stock come from the illustrative tables in
  `data/demo/recipe-table-v1` and `data/demo/stock-snapshot-v1`. Ingredient costs
  use ONS 2019 retail prices converted at 1 GBP = 1.2772 USD; unpriced ones are 0.

### Run

1. Rebuild the cleaned dataset (it is gitignored) from the downloaded source files,
   from the repository root:

   ```sh
   python -m ml.src.data.clean_takeaway <path-to-source-datasets> \
     --output-dir ml/reports/indian-takeaway-clean-v1
   ```

2. Create a new local PostgreSQL database, point `DATABASE_URL` at it and apply the
   migrations (`alembic upgrade head`).
3. From `backend/`:

   ```sh
   ../.venv/bin/python -B -m app.seed_takeaway                # ends Sat 2026-12-05
   ```

The command accepts only local PostgreSQL, refuses to run if any table it loads
already has rows, inserts everything in one transaction, and moves ID sequences past
the loaded rows so the API can insert more afterwards. There is no reset option: to
start over, drop and recreate the demo database.

### Verification

`tests/test_seed_takeaway.py` checks the whole-week date shift and the local-only
guard without a database. Its non-empty-table refusal check uses the same
`RESTROPILOT_TEST_DATABASE_URL` scratch database as the seed tests above. A full load
on a freshly migrated database gave the row counts above, and the dashboard's last
seven days (Sun 2026-11-29 to Sat 2026-12-05) match the ML demo sales report:
R1 102 orders / 3,411.90, R2 132 orders / 4,593.15.
