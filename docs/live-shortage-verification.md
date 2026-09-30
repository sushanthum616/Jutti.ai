# Live shortage-preview verification

## Checkpoint — September 29, 2026

Frontend implementation: `a8f4436`; browser/layout checkpoint: `0c2c448`, on
`feature/shortage-preview-adapter` based on main `3a15c0b`. PR #50 remained open,
so related UI work continued on that same feature branch. It merged during this
work; the three new checkpoints were preserved on `feature/shortage-preview-ui`,
local main was fast-forwarded to `a08f019`, and that main was merged into the new
branch. Upstream changes were consumption evidence/docs; tested application files
were unchanged by synchronization.

The new `/inventory/shortages` screen provides a manual menu plan, whole-quantity
validation, add/remove controls, explicit inactive status and a calculation-only
preview. Results preserve exact quantities, units, submitted plan and saved-stock
timestamps in the selected restaurant timezone. Unknown stock is distinct from
known zero; changing plan/restaurant invalidates results and pending requests.
Errors retain the draft for correction/retry. No forecast, reservation, purchase
or stock deduction is implemented.

## Controlled regression checks

- All **244 tests across ten files passed**, including 15 new UI tests and the
  previous 91 menu/preview adapter tests.
- Formatting, ESLint, TypeScript and production build passed. After aligning form
  control styling, formatting/lint/TypeScript and four shortage browser cases
  passed again.
- The complete browser suite passed **26 desktop/mobile tests**, including new
  keyboard submission, exact POST body, huge quantities, distinct unknown/zero/
  sufficient statuses, retry, context changes, reload and axe WCAG 2 A/AA checks.
- Browser screenshots were inspected. Wide results scroll inside a keyboard-
  focusable region; neither tested viewport had horizontal page overflow.

Those tests use controlled HTTP responses; they are separate from the live proof.

## Real PostgreSQL → API → browser result

Reused the existing isolated Mac PostgreSQL 16.15 demo at `127.0.0.1:55432`,
database `restropilot_dashboard_demo`, already at migration `0278b1d6bd85` with
21 synthetic records across 11 application tables (both stock-history tables
empty). No migration, seed or dependency installation was needed in this task.
Private configuration remained under ignored `.cache/dashboard-local/`.

FastAPI used the retained read-only connection at `127.0.0.1:8000`; Vite served
`http://127.0.0.1:5173`, with API base `http://localhost:8000/api/v1`.
Installed Chrome 153.0.8010.54 checked desktop 1440 × 1000 and mobile 390 × 844.

The real restaurant/menu reads exposed synthetic restaurant ID 1 and Rice Side
menu ID 2. These were observed IDs, not frontend constants. Independent read-only
SQL joined its recipe and saved inventory; the plan was 60 whole Rice Sides:

| Ingredient | Required | Saved stock | Shortage | Unit |
| --- | --- | --- | --- | --- |
| Rice, ID 1 | 6000.0000 | 5000.0000 | 1000.0000 | grams |

The actual POST `/api/v1/restaurants/1/inventory/shortages/preview` body was:

```json
{"items": [{"menu_item_id": 2, "quantity": 60}]}
```

Both viewports compared all four response fields and the complete ingredient row
against SQL-derived expectations: `current_recipes_and_saved_stock`, exact plan,
quantities above, status `shortage`, and timestamp `2026-01-15T18:00:00Z`.
The screen displayed January 15, 10:00 AM in America/Los_Angeles.

Checks passed for real menu selection, no premature POST, exact request/response,
CORS allow-origin `http://127.0.0.1:5173`, rendering, refresh, failure/retry, draft
retention, edit invalidation, shared inventory selection and reload. Three real
successful responses were checked per viewport. Only the failure scenario aborted
browser requests; interception was removed before retry. No successful response
was supplied by a fixture. No browser page errors occurred.

## State preservation

Before/after read-only snapshots matched every public table record, revision,
column definition, constraint, index, sequence definition and sequence state:

```text
c6a0d6164a1902a165ae9fce072d45598479ce114f7e022d43d46f1c03fca550
```

All 21 records remained unchanged; stock-operation/movement tables stayed empty.
The temporary API, frontend and database processes were stopped after checking;
the retained demo was not deleted. No teammate/shared database was accessed.

Local evidence remains ignored under `.cache/dashboard-local/`:
`shortage-before.json`, `shortage-after.json`, `shortage-expected.json`,
`shortage-browser-results.json`, and `live-shortage-desktop.png` /
`live-shortage-mobile.png`. Earlier verification artifacts were preserved.
Ad hoc helpers remain at `/private/tmp/shortage-snapshot.py` and
`/private/tmp/shortage-live.cjs`; these are not permanent CI tests.

To demonstrate again, reuse [the local service restart commands](live-dashboard-verification.md#restart-this-macs-local-demo),
open `/inventory/shortages`, select the returned restaurant and Rice Side, add it,
enter 60 and preview. Do not migrate or seed merely to restart the demo.

## Limits and next action

Live proof covers one synthetic restaurant and one single-item shortage plan.
Unknown/zero/sufficient stock, large aggregates, missing menus and cross-restaurant
changes were checked through controlled tests, not manufactured database states.
This does not verify production authentication, deployment, Safari, concurrent
writers, ML plans or operational stock writes, nor close the team's milestone.

Next: review/demo both inventory-intelligence screens with the backend owner and
confirm team acceptance. Coordinate the next endpoint-backed frontend slice with
the current teammate handoff before replacing another demo screen. GitHub CI for
the final PR head must be assessed separately from this local evidence.
