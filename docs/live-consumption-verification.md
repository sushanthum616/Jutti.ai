# Live ingredient consumption integration verification

Verified: September 29, 2026  
Owner: Sushant Humagain — Backend / Database  
Branch: `test/live-consumption-integration`  
Application checkpoint: `e1f68a5`  
Milestone: #2A — Inventory Intelligence; project stage: Week 5

## Result and scope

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
