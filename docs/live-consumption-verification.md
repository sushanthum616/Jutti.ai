
# Live ingredient consumption verification

Two independent verification runs passed on September 29, 2026.
Each report retains its own environment, IDs, tests, evidence and cleanup results.

- Windows/WSL: temporary migrated database; restaurant 30; database deleted afterward.
- Mac: retained isolated demo database; restaurant 1; services stopped afterward.

Both verified the real PostgreSQL → FastAPI → React consumption flow.
Neither completes the entire inventory milestone.
## Windows/WSL — isolated temporary database verification

Verified: September 29, 2026  
Owner: Sushant Humagain — Backend / Database  
Branch: `test/live-consumption-integration`  
Application checkpoint: `e1f68a5`  
Milestone: #2A — Inventory Intelligence; project stage: Week 5

### Result and scope

**Passed:** real PostgreSQL → FastAPI → React Estimated usage screen, using
an isolated migrated database and clearly synthetic records. Browser API responses
were not intercepted or mocked. This closes the populated/empty-period live
consumption checkpoint identified in the inventory intelligence handoff.

This verifies current-recipe estimates, not historical stock deductions. It does
not activate the development stock ledger, implement public stock writes, prove
shortage-preview UI or agent integration, or complete the entire inventory milestone.
Milestone #1 remains previously team-accepted.

## Environment and isolation

- PostgreSQL 16, existing local Docker service healthy.
- Temporary database: `restropilot_seed_test_consumption_060cc941311e`.
- Applied existing Alembic head: `0278b1d6bd85`; no migration edits.
- Verified all 11 application tables: restaurants, users, menu_items, ingredients,
  recipe_items, inventory, orders, order_items, expenses, inventory_operations,
  inventory_movements. The additional alembic_version table recorded the head.
- Ran existing consumption tests before seeding the browser fixture.
- Loaded the existing `app.seed` synthetic fixture: 21 application records.
  Stock operation/movement tables remained empty; no opening or stock mutation
  was performed.
- Backend: `http://127.0.0.1:8001`; frontend: `http://127.0.0.1:5174`.
- Browser: installed Windows Chrome controlled through Playwright.
  Desktop viewport 1440 × 1100; mobile-sized viewport 390 × 844.
  This is viewport testing, not a physical mobile-device or Safari test.
- DATABASE_URL and the test database URL were supplied privately to child
  processes. CORS_ALLOWED_ORIGINS was temporarily set to the frontend origin.
  Frontend process used VITE_API_BASE_URL=http://127.0.0.1:8001/api/v1 and
  VITE_DATA_MODE=api. No .env or application configuration file was edited.
- Backend ran Uvicorn on port 8001; frontend ran the existing Vite entry point
  with port 5174 and strictPort. No dependencies were installed.

## Independent source-record calculation

The database-generated IDs were discovered rather than assumed. Restaurant 30
was RestroPilot Demo (Synthetic), timezone America/Los_Angeles.

For local date 2026-01-15, the completed order contained two Rice and Chickpea
Bowls (menu 48) and one Rice Side (menu 49). Another open order contained one bowl;
that line was excluded.

| Ingredient / ID | Current recipe calculation | SQL expectation | API and browser |
| --- | --- | --- | --- |
| Rice / 71 | 2 × 150 + 1 × 100 | 400.0000 grams | 400.0000 grams |
| Chickpeas / 72 | 2 × 100 | 200.0000 grams | 200.0000 grams |
| Tomato / 73 | 2 × 50 | 100.0000 grams | 100.0000 grams |

Independent SQL joined scoped orders, order items, menu items, recipes and
ingredients, selected completed orders, grouped completion timestamps by the
restaurant's local date, and summed sold quantities × current recipe quantities.
It did not invoke the application's consumption calculator.

IDs are specific to this temporary run. Earlier PostgreSQL tests advanced
sequences; a fresh seed need not use these same IDs.

## Actual requests and responses

Populated request:

```text
GET /api/v1/restaurants/30/inventory/consumption?start_date=2026-01-15&end_date=2026-01-15
```

HTTP 200 returned restaurant_id 30, timezone America/Los_Angeles,
start_date/end_date 2026-01-15, calculation_basis current_recipes, and the exact
three ingredient objects shown above. The complete response and browser network
captures are retained in [evidence.json](evidence/live-consumption/evidence.json).

Empty-period request:

```text
GET /api/v1/restaurants/30/inventory/consumption?start_date=2026-01-16&end_date=2026-01-16
```

HTTP 200 returned the matching context and `ingredients: []`. Both browser
viewports displayed “No completed-order usage for this period.”

## Verification performed

- Existing consumption schema, calculation, service, API and PostgreSQL tests:
  **259 passed, 2 existing dependency warnings, 5.43 seconds**.
- Test invocation from backend, with the isolated URL supplied privately:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/test_ingredient_consumption*.py
```

- All 11 tables and Alembic revision verified before live reads.
- Direct real HTTP responses matched the independently calculated source values.
- CORS GET response and OPTIONS preflight allowed precisely the test frontend origin.
- At each viewport, selected the actual restaurant and explicit dates; confirmed
  no consumption request before submission.
- Captured real browser responses, asserted HTTP 200 and complete response equality.
- Rendered all three exact four-place quantities, ingredient IDs/names and units.
- Displayed restaurant timezone and current-recipe/read-only interpretation.
- Changing dates removed stale rows before the next submission.
- Verified the real empty-period response and UI.
- No uncaught page errors; no document-level horizontal overflow in the empty state.
- Visually inspected all four screenshots: readable quantities/units and no
  visible clipping or overlapping content.
- No full backend or full frontend regression suite was rerun for this
  documentation-only checkpoint. The 259-test result is the current test evidence.
- No new accessibility audit, failure-injection UI test, or other browser-engine
  test was performed. Earlier mocked tests are separate evidence.

## Screenshots

### Desktop — populated period

![Desktop consumption results](evidence/live-consumption/desktop-usage.png)

### Mobile-sized viewport — populated period

![Mobile-sized consumption results](evidence/live-consumption/mobile-usage.png)

### Desktop — empty period

![Desktop empty period](evidence/live-consumption/desktop-empty.png)

### Mobile-sized viewport — empty period

![Mobile-sized empty period](evidence/live-consumption/mobile-empty.png)

## Preservation and cleanup

Read-only repeatable-read snapshots included every public table's rows, column
definitions, primary/foreign/unique/check constraints, indexes and sequence
last_value/is_called. Canonical snapshots matched before and after verification.

- Development stayed at revision `21719c1643d3`, with 21 application records.
- Development SHA-256 before and after:
  `3c0eb450a4acc0fdb2dedafd4b912e880bd85e6f214ce0e4e46c99b57d240942`.
- Seeded scratch state was identical before and after HTTP/browser reads:
  `45f507560993f9a90d54f4290d56c159b1704b39a2f25c1e6d44af9c1e22b2c2`.
- Temporary API/Vite processes stopped; the created test database was deleted
  and its absence verified. Existing development PostgreSQL was left running.
- An initial runner path-handling error occurred after migration and before
  tests/seeding. Its database,
  `restropilot_seed_test_consumption_1485e3822122`, was deleted and development
  was confirmed unchanged before the successful retry.
- In-app browser initialization failed. WSL Playwright's expected browser revision
  was absent; the older cached Linux browser lacked libnspr4.so. Installed Windows
  Chrome succeeded without any installation.
- Two existing dependency warnings remained (Starlette/httpx and AnyIO);
  no dependency changes were made.
- Application code, migrations, models, frontend source, protected local progress
  documents and presentations were untouched. No Git mutations were performed.

## Next checkpoint

Review and merge this verification evidence through the user's Git workflow.
This report supersedes the pending live-consumption statement for the exact
synthetic dataset and viewport scope tested here. It does not imply that the
normal development database has been upgraded or that all inventory milestone
acceptance criteria are complete.
## Mac — retained isolated demo verification

### Environment checkpoint — September 29, 2026

Application base: `d7040f3` after pulling merged `origin/main`. Verification branch:
`test/live-consumption-verification`. No application code, dependencies or
`AGENTS.md` changes are included.

Reused the previously authorized isolated Mac PostgreSQL 16 demo at
`127.0.0.1:55432`, database `restropilot_dashboard_demo`, with private configuration
under ignored `.cache/dashboard-local/`. No teammate/shared database was accessed.

Preflight found revision `21719c1643d3` and 21 synthetic records across nine
application tables. A private custom-format backup was created outside Git at
`/private/tmp/restropilot-consumption-premigration.dump`; archive listing passed,
but restore was not tested. After inspecting the schema-only migration, applied
`0278b1d6bd85` exclusively to this demo. Every existing record matched the saved
pre-migration values; new `inventory_operations` and `inventory_movements` tables
were empty. No seed, stock backfill, manual schema edits or downgrade was run.

The older revision stated in the database runbook is a historical checkpoint;
current source includes the newer migration. This verification uses the new head.

Independent read-only SQL joined completed orders, their items, current recipes
and ingredients, filtering completion dates in the restaurant timezone. For the
returned synthetic restaurant ID 1 and January 15, 2026, expected usage is:

| Ingredient ID | Name | Exact estimated quantity | Saved unit |
| --- | --- | --- | --- |
| 1 | Rice | 400.0000 | grams |
| 2 | Chickpeas | 200.0000 | grams |
| 3 | Tomato | 100.0000 | grams |

This is a current-recipe estimate, not historical stock consumption.

## Real browser verification — passed

FastAPI used the existing private `restropilot_reader` connection on loopback port
8000. Its default transactions are read-only, with no INSERT/UPDATE/DELETE privilege
on orders. Vite served the merged frontend at `http://127.0.0.1:5173` in development
mode; the configured API base was `http://localhost:8000/api/v1`. Chrome
153.0.8010.54 ran at desktop 1440 × 1000 and mobile 390 × 844.

Both viewports passed the following checks:

- No consumption request before explicit restaurant and date submission.
- Real GET `/api/v1/restaurants/1/inventory/consumption?start_date=2026-01-15&end_date=2026-01-15`
  returned HTTP 200 with all six fields matching independent SQL expectations:
  restaurant 1, America/Los_Angeles, both dates, `current_recipes`, and the three
  exact ingredient records above.
- Each exact quantity rendered alongside its name, ID and saved unit; returned
  date/timezone and current-recipe basis were visible. Desktop/mobile screenshots
  were visually inspected, with no horizontal page overflow.
- Exact CORS allow-origin was `http://127.0.0.1:5173`.
- Refresh repeated the real read. Simulated connection failure removed prior
  quantities, showed an error rather than an empty result, and retained inputs.
  Removing the request abort and retrying recovered using the real service.
- Editing dates cleared previous values. January 16 returned `ingredients: []`
  and the explicit empty-period message; independent SQL confirmed no completed
  orders for that date. Returning to January 15 restored actual estimates.
- Navigating to saved inventory retained restaurant selection and displayed the
  existing `5000.0000` rice balance. Reloading cleared selection/results.
- No browser page errors; API requests used only GET/OPTIONS.

Five successful consumption responses per viewport were compared in full with the
expected response. Successful requests were never replaced by mocked JSON. Only
the failure case intercepted requests, aborting them in the browser; interception
was removed before retry.

## Preservation and retained evidence

After the schema upgrade, before/after snapshots of all 11 application tables,
21 records, Alembic revision, column metadata, constraints, indexes and sequence
state matched exactly. Both snapshot SHA-256 values were:

```text
c6a0d6164a1902a165ae9fce072d45598479ce114f7e022d43d46f1c03fca550
```

The schema upgrade was a separate setup write; the browser verification changed
no database state. The two new stock tables remained empty. API, Vite and the
isolated PostgreSQL process were stopped after verification; data/configuration
were retained. No dependencies were installed.

Machine-local artifacts remain ignored under `.cache/dashboard-local/`:
`consumption-before.json`, `consumption-after.json`, `consumption-expected.json`,
`consumption-browser-results.json`, `consumption-premigration-rows.json`, and
`live-consumption-desktop.png` / `live-consumption-mobile.png`. Earlier dashboard
artifacts were preserved. Credentials and database artifacts are not committed.
The ad hoc verification helpers are retained under `/private/tmp/consumption-*.py`
and `/private/tmp/consumption-live.cjs`; these are not permanent CI tests.

To repeat the demonstration, use the service restart commands in
[the dashboard report](live-dashboard-verification.md#restart-this-macs-local-demo),
then visit `/inventory/consumption`, select the returned synthetic restaurant and
enter January 15, 2026 for both dates. This demo is now at `0278b1d6bd85`; do not
repeat migrations or seed simply to restart it. Keep the exact CORS origin.

## Limits and next step

This proves the local current-recipe consumption read using one synthetic
restaurant, Chrome and Vite development mode. It does not establish authentication,
production deployment, Safari support, concurrent-write consistency, stock-write
workflows or overall milestone acceptance. Multiple restaurants, malformed records
and unusually large quantities remain covered by controlled tests from PR #45,
not manufactured database records in this run.

Application code did not change, so the previously passing 138 unit/component and
22 controlled browser tests were not rerun for this documentation-only checkpoint.
The new evidence is the real two-viewport database/API/browser check above; CI
status for this PR must be assessed separately.

Next frontend task: implement the validated planned-demand shortage-preview
consumer, beginning with menu-item selection and adapter contract tests from the
[inventory intelligence handoff](inventory-intelligence-handoff.md). Preserve
unknown stock distinctly from zero stock; do not introduce automatic deductions
or purchasing. Team acceptance remains a separate review.
