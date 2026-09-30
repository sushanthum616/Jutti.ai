# Live ingredient consumption verification

## Environment checkpoint — September 29, 2026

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
