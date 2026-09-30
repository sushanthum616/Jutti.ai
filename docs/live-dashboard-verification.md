# Live dashboard integration verification

> Subsequent status: the team confirmed Milestone #1 accepted on September 27.
> See the [inventory intelligence handoff](inventory-intelligence-handoff.md) for
> the current next task. Pending-sign-off statements below describe the earlier
> verification checkpoint; this conflict resolution does not rerun that verification.

## Checkpoint

- Date: September 26, 2026.
- Application commit: `e71e4d2` (merged PR #31; final feature commit `fcb78b0`).
- Verification branch: `test/live-dashboard-verification`.
- Documentation synchronized with `main` at `1085b82` after the checks; its newer
  changes do not alter the tested frontend/backend application files.
- Result: **local PostgreSQL → FastAPI → React dashboard passed**, using real
  HTTP responses and the repository's synthetic seed.
- Scope: the read-only dashboard slice is ready for teammate review. This report
  does not independently close the team's overall Milestone #1.

Application code, migrations, seed and dependency manifests/lockfiles were
unchanged by this work. The PR contains documentation only and preserves the
upstream removal of `AGENTS.md`; that file is not restored or included in the diff.

A separate teammate Windows/Compose verification merged in PR #32 while this Mac
setup was running. Its original evidence is retained in
[the frontend checkpoint](frontend-dashboard-checkpoint.md#separate-teammate-verification).
This report supplies the independently verified Mac environment and restart path.

## Authorized local environment

The initial Mac preflight found no backend environment, PostgreSQL runtime or
running API. After user authorization, the following setup was created:

| Component | Verified configuration |
| --- | --- |
| PostgreSQL | Homebrew PostgreSQL 16.15, native Apple Silicon macOS |
| Isolated cluster | `.cache/dashboard-local/pgdata`, TCP `127.0.0.1:55432`; no Unix socket listener |
| Database | `restropilot_dashboard_demo`, newly created and initially empty |
| Migration | Existing `21719c1643d3` applied only to that new database |
| Data | Existing synthetic seed inserted 21 records across nine application tables |
| Python | 3.12.14, `backend/.venv`, repository `requirements-dev.txt` |
| Node / npm | 24.14.0 / 11.9.0 |
| Frontend | Clean `npm ci`, production build at `http://127.0.0.1:5173` |
| API | FastAPI on `127.0.0.1:8000`; frontend base `http://localhost:8000/api/v1` |
| Browser | Installed Chrome 153.0.8010.54, desktop 1440 × 1000 and mobile 390 × 844 |
| CORS | Exact allowed browser origin `http://127.0.0.1:5173` |

Homebrew installed required PostgreSQL dependencies. Its default cluster
initialization was skipped, and no login/background service was enabled. A stalled
GNU dependency mirror was replaced with the primary HTTPS download, checked
against Homebrew's SHA-256 before continuing. Some dependencies compiled from
source; Homebrew classified this macOS 14 environment as Tier 3. This run does not
verify Docker or change the team's Compose configuration.

Private connection configuration is retained in `.cache/dashboard-local/api.env`
with mode `0600`; the enclosing setup directory is `0700` and ignored by Git.
The root `.env` remains absent. No credential values are included in this report.
The API uses `restropilot_reader`, with SELECT access and default read-only
transactions. Permission inspection confirmed no INSERT, UPDATE or DELETE access
on `orders`. Administrative setup credentials remain separately private and are
not used by the API or frontend. No existing database or data directory was reused.

## Database, API and rendered results

The real restaurant list returned **RestroPilot Demo (Synthetic)**, ID **1**, USD,
America/Los_Angeles. ID 1 is an observed value, not a frontend constant.

Read-only SQL inspected the order/item records and independently checked the
subtotal for January 15. Completed order 1 contained `2 × 11.50 = 23.00` and
`1 × 4.00 = 4.00`. Open order 2 contained `1 × 12.00` and was excluded.

The browser then requested:

```text
GET /api/v1/restaurants/1/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15
```

The real HTTP 200 response was:

```json
{
  "restaurant_id": 1,
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "start_date": "2026-01-15",
  "end_date": "2026-01-15",
  "completed_order_count": 1,
  "sales_revenue": "27.00"
}
```

Both viewports displayed **1 completed order** and **USD 27.00**, with the returned
dates/timezone. January 16 returned count 0 and `"0.00"`, and the UI displayed the
zero-sales message. No successful response was replaced by a fixture or intercepted
JSON payload. Five successful summary responses were checked on each viewport.

| Browser check | Desktop and mobile result |
| --- | --- |
| No summary request before explicit restaurant/date selection | Passed |
| Exact seven-field API response equals source-record expectation | Passed |
| Actual summary response allows the exact browser origin | Passed; API also logged successful OPTIONS preflights |
| Refresh repeats the real read | Passed |
| Change dates hides prior totals; empty period is distinct from error | Passed |
| Simulated connection failure hides totals and offers retry | Passed |
| Remove failure simulation and retry against the real API | Passed |
| Navigate to Live inventory with the shared selected restaurant | Passed; saved `5000.0000` rice quantity displayed |
| Reload dashboard clears selection and totals | Passed |
| Horizontal page overflow at the tested viewports | None |
| Browser page errors | None |

Only the failure scenario used request interception, to abort summary requests in
the disposable browser session. It did not stop or corrupt the backend/database.
Interception was removed before retry; successful retry used the real service.
Desktop/mobile screenshots were visually inspected: controls, context and both
metrics fit their layouts.

## Preservation and validation

Read-only snapshots before and after the browser check matched for all public
tables and records, migration revision, column metadata, constraints, indexes,
sequence definitions and `last_value` / `is_called` state. There were nine
application tables with 21 records, plus one Alembic revision row. Both snapshot
SHA-256 values were:

```text
152c6afa6494d41b79a4f61ca507eeb8e358f75895c552f430f4395063d43738
```

Creation, migration and seeding were authorized setup writes to the new isolated
database. The subsequent verification was read-only and preserved its state.

- Clean `npm ci`: 296 packages added, 297 audited; zero vulnerabilities reported
  by that run (a point-in-time install result, not a permanent security claim).
- Frontend formatting, ESLint, TypeScript and production build: passed.
- Frontend component/contract tests: **70 passed across six files**.
- Python `pip check`: no broken requirements.
- Ad hoc real browser verification: passed on both viewports as detailed above.
- The full backend and mocked E2E suites were not rerun in this checkpoint;
  their successful GitHub runs for `fcb78b0` are linked in
  [the frontend checkpoint](frontend-dashboard-checkpoint.md).

Local evidence is retained under the ignored `.cache/dashboard-local/` directory:
`before.json`, `after.json`, `expected.json`, `browser-results.json`, and
`live-dashboard-desktop.png` / `live-dashboard-mobile.png`. These files are not
committed assets. The ad hoc browser script is not a new CI regression test.

## Restart this Mac's local demo

The temporary API, frontend and isolated PostgreSQL processes were stopped after
verification. Installed packages, the dedicated cluster and private configuration
were retained. These commands reuse that existing setup; they do not migrate or
seed it again. Do not point the backend test suite at this populated demo database.

From this checkout's repository root, start its dedicated database:

```sh
/opt/homebrew/opt/postgresql@16/bin/pg_ctl \
  -D "$PWD/.cache/dashboard-local/pgdata" \
  -l "$PWD/.cache/dashboard-local/postgres.log" -w start
```

In a backend terminal, starting from the repository root:

```sh
cd backend
.venv/bin/python -B -m uvicorn app.main:app \
  --host 127.0.0.1 --port 8000 \
  --env-file ../.cache/dashboard-local/api.env
```

In a separate frontend terminal, starting from the repository root:

```sh
cd frontend
npm run build
npm run preview -- --port 5173 --strictPort
```

Open `http://127.0.0.1:5173/dashboard/live`, select the returned synthetic
restaurant, and enter `2026-01-15` for both dates. For frontend editing, use
`npm run dev -- --port 5173 --strictPort` instead of the build/preview commands.
Keep demo data mode for the other screens; Live dashboard always calls the API.
Only the exact configured browser origin is allowed, so use `127.0.0.1:5173`.

Stop the API/frontend with Ctrl+C in their own terminals, then stop only this
cluster from the repository root:

```sh
/opt/homebrew/opt/postgresql@16/bin/pg_ctl \
  -D "$PWD/.cache/dashboard-local/pgdata" -m fast -w stop
```

These machine-local files are not shared through Git. Teammates should use their
own configured backend or the existing [database runbook](database-operations.md).
Do not share `api.env`, `admin.json` or the data directory. The Python environment
uses this Mac's bundled Python 3.12 installation and may need recreation if that
runtime is relocated; dependency manifests remain the source for reinstalling.

## Limits and next action

Only one restaurant exists in this dataset. Cross-restaurant switching, malformed
responses, large monetary amounts, missing restaurants and invalid records remain
covered by controlled tests; they were not manufactured in this database. Browser
verification used a production preview and Chrome, not Safari or a deployed service.
The read-only role is local verification configuration, not application login or
tenant authorization. This does not establish write flows, authentication,
concurrent-write behavior, advanced analytics, ML/agents or deployment.

Next: review this evidence with the backend owner, demonstrate the retained local
setup, and agree whether the team's remaining Milestone #1 gates are satisfied.
Do not silently convert this frontend verification into overall team sign-off.
