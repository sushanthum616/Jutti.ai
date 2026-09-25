# Live inventory integration verification

## Checkpoint

- **Verification date:** 2026-09-24.
- **Tested commit:** `24f7aaacd857bee749e48b4f087087449f939f07` (backend and frontend in the same checkout).
- **Branch:** `test/live-inventory-integration`.
- **Owner:** Person 3 — Backend / Database Engineer.
- **Project milestone:** Milestone #1 — working DB → FastAPI → React dashboard.
- **Task:** Verify the existing read-only PostgreSQL → FastAPI → React inventory flow.
- **Result:** The live inventory slice passed. This does not mark the overall team milestone complete.

This is evidence from the local checkpoint, not a guarantee about subsequent
checkouts or running services. No application code, models, migrations, API
contracts, environment files, or database records were changed for the check.

The protected `backend-progress.md` still describes an earlier Week 2 migration
blocker, and `frontend-demo.md` still says the live check has not run. Those
historical statements do not describe this checkpoint. Neither file was edited.
This report records integration evidence without independently advancing the
team's project stage or adopting the narrower M1 definition in the proposed
`milestone-roadmap.md`.

## Environment and safeguards

| Component | Verified setup |
| --- | --- |
| Database | Existing Docker Compose `db` service, PostgreSQL 16 |
| Migration revision | `21719c1643d3` in `alembic_version` |
| Backend | Existing `backend/.venv`; FastAPI served locally on port 8000 |
| Frontend | Existing Vite production build, served at `http://127.0.0.1:5173` |
| Frontend API base | `http://localhost:8000/api/v1` |
| Data mode | Default demo mode for illustrative screens; live inventory always uses the real API |
| Node / npm | Node 24.15.0 / npm 11.12.1 |
| Browser | Installed Chrome 153.0.8010.53, driven by the existing Playwright dependency |
| Viewports | Desktop 1440 × 1000; mobile 390 × 844 |

The existing database container had stopped during the interruption.
`docker compose start db` restarted that container; it subsequently reported
healthy. No container, volume, or database was recreated.

Database inspection used read-only transactions. The temporary API process used
`PGOPTIONS=-c default_transaction_read_only=on` and process-only
`CORS_ALLOWED_ORIGINS=["http://127.0.0.1:5173"]`. No persistent CORS or database
configuration was changed. Credentials were loaded through the existing settings
layer and were not included in the report or screenshots.

## Live data and observed results

The restaurant was selected from the actual API response:
**RestroPilot Demo (Synthetic)**, ID **1**, currency **USD**, timezone
**America/Los_Angeles**. These are observed values, not IDs to hard-code in clients.

| Ingredient | ID | PostgreSQL quantity | API and React quantity | Unit | Active |
| --- | --- | --- | --- | --- | --- |
| Rice | 1 | 5000.0000 | 5000.0000 | grams | Yes |
| Chickpeas | 2 | 3000.0000 | 3000.0000 | grams | Yes |
| Tomato | 3 | 2000.0000 | 2000.0000 | grams | Yes |

All three balances had the stored timestamp `2026-01-15T18:00:00+00:00`.
The UI retained that instant and displayed it in the restaurant timezone as
January 15, 2026, 10:00 AM PST. The dataset is synthetic; its timestamps are not
the verification date.

The browser received HTTP 200 from each real endpoint:

- `GET /api/v1/restaurants`
- `GET /api/v1/restaurants/1/ingredients`
- `GET /api/v1/restaurants/1/inventory`

Each observed response allowed the exact browser origin through
`Access-Control-Allow-Origin: http://127.0.0.1:5173`.
Ingredient names, IDs, units, active states, quantities, restaurant scope, and
timestamps were compared across the database, returned JSON, and rendered UI.
The successful data path did not substitute mocked responses or demo fixtures.

| Check | Result |
| --- | --- |
| Select a returned restaurant and load all three named balances | Passed |
| Preserve four decimal places without conversion or rounding | Passed |
| Search by ingredient name and ID | Passed |
| Show a no-match state, then restore rows when search clears | Passed |
| Refresh balances from the real API | Passed |
| Preserve selection while navigating through Backend connection back to Live inventory | Passed |
| Clear selection and displayed balances on a full reload | Passed |
| Format timestamps in the selected restaurant timezone | Passed |
| Mobile document width does not exceed the 390 px viewport | Passed; not a full mobile usability sign-off |
| Show a connection error without stale balances or a demo fallback | Passed |
| Retry successfully against the real API after the simulated failure | Passed |
| Browser page errors during the checked flow | None observed |

The failure check aborted API requests only inside the disposable browser
session. It did not stop PostgreSQL or simulate a real backend outage.
Request interception was removed before retrying against the real service.

Only one restaurant existed in the local dataset. Cross-restaurant switching,
late responses, inactive ingredients, missing/zero balances, and malformed
responses were covered by existing mocked tests where applicable; they were
not manufactured in the development database.

## Database preservation

Read-only snapshots were compared before and after the live browser check.
They included the table list, revision, per-table row counts and content hashes,
schema metadata (columns, primary/foreign keys, uniqueness, checks and indexes),
and public sequence metadata/values.

All compared values were unchanged. Nine application tables plus
`alembic_version` existed, with these application row counts:

| Table | Rows |
| --- | --- |
| restaurants | 1 |
| users | 1 |
| menu_items | 2 |
| ingredients | 3 |
| recipe_items | 4 |
| inventory | 3 |
| orders | 2 |
| order_items | 3 |
| expenses | 2 |
| **Total** | **21** |

This comparison verifies unchanged observed state across this check. It is not
a new migration application, downgrade test, or independent audit of every
constraint against the approved design. No seed, write API, upgrade, downgrade,
table creation, or database reset was run.

The temporary API and frontend processes were stopped afterward. The existing
PostgreSQL service was left running and healthy.

## Installation, build, and test evidence

Commands below ran from `frontend/`. Installation was explicitly authorized
for the existing lockfile; no dependency manifest or lockfile was changed.

| Command / run | Result |
| --- | --- |
| `npm ci` | 295 packages installed; 296 audited; 0 vulnerabilities reported at that time |
| `npm run build` | Passed TypeScript and Vite production build |
| Initial `npm test`, alongside the build | 32 passed, 1 failed |
| `npm test -- --maxWorkers=1` | 29 passed, 4 failed |
| `npm test -- tests/workflows.test.tsx --maxWorkers=1 --testTimeout=20000 --reporter=dot` | 7 passed |
| Final `npm test -- --reporter=verbose` | **33 passed across 4 files**, using the original timeout and worker settings |

The failing file was `frontend/tests/workflows.test.tsx`:

- Menu deep-link/category workflow: the expected dialog was not found.
- Assistant approval workflow: exceeded the default 5-second test timeout.
- Assistant modification workflow: exceeded the default 5-second test timeout.
- Backend connection/selection workflow: exceeded the default 5-second test timeout.

All four later passed without source or test configuration changes.
The results suggest timing sensitivity, but the exact root cause was not
established. The failures are recorded rather than treated as permanently fixed.
No persistent timeout increase, skipped assertion, or frontend patch was made.

The full backend suite, frontend lint, and complete browser E2E suite were not
rerun as part of this checkpoint. The live browser check was an ad hoc verification,
not a newly committed automated test.

## Evidence and limits

Desktop and mobile screenshots were captured as local session artifacts named
`restropilot-live-inventory-desktop.png` and
`restropilot-live-inventory-mobile.png`. They are not committed repository
assets or prerequisites for reading this report. The desktop image showed the
three real saved balances. The mobile capture was not sufficient for full visual
sign-off; the automated width assertion is the limited mobile result recorded here.

Database/API/UI comparisons and browser assertions provide the integration
evidence; screenshots alone do not prove database persistence or CORS correctness.
No credentials or real restaurant data were included.

This checkpoint does not establish live analytics, finance calculations,
forecasting, AI integration, write flows, authentication, deployment, CI status,
or completion of the overall dashboard milestone. Existing illustrative screens
remain distinct from the live inventory view.

## Handoff

The existing live inventory slice is verified locally and ready for review with
the intermittent-test caveat above. This report is the only new repository file
for the checkpoint; protected local guidance, the progress tracker, and
`docs/presentations/` remain untouched.

**Single next task:** Review and commit this verification report through the
user-managed Git workflow. Push and PR review can follow at the feature checkpoint.
No additional implementation is included in this task.

Related documentation:

- [Inventory API contract](inventory-api-contract.md)
- [Ingredient API contract](ingredient-api-contract.md)
- [Frontend handoff](frontend-handoff.md)
- [Frontend demo and live verification procedure](frontend-demo.md)
