# Assistant and live dashboard frontend handoff

Date: October 7, 2026. Branch: `feature/agent-dashboard-evidence`.
Base: `main` at `3a6909a`, after pulling the merged dashboard theme work.

## Current verification status, November 12

Ronish completed the real dashboard and Assistant check for synthetic restaurant 1. For January 15, 2026, the dashboard and agent agreed on one completed order and USD 27.00. [Paired sales results](https://github.com/sushanthum616/RestroPilot/pull/88#issuecomment-6158120378)

On October 31, the Rice evidence card opened `/inventory/live`, kept restaurant 1 selected, and displayed 5000.00 grams for the backend quantity of 5000.0000 grams. This supersedes the pending single-restaurant checks in the historical notes below. [Live stock navigation result](https://github.com/sushanthum616/RestroPilot/pull/112#issuecomment-6546986509)

The agent still uses its server-configured restaurant. Verifying a signed-in manager’s authorized scope across restaurants requires the agent and backend access contract. [Coordination request](https://github.com/sushanthum616/RestroPilot/pull/88#issuecomment-6839509364)

## October 31 — stock evidence frontend dependency for PR #112

Branch: `fix/frontend-stock-evidence-link`, based on main `3521507`.
The frontend now permits the exact `/inventory/live` route (and the existing
query-string suffix form) in `internalHref`. Legacy routes remain accepted for
compatibility. External URLs, lookalike paths, nested paths, path traversal,
fragments and encoded/backslash route variants remain rejected.

The final pattern is:

```regex
^/(?:inventory|finance|forecast|menu|orders|dashboard/live|inventory/live)?(?:\?[^#]*)?$
```

It exactly matches PR #112's `agents/tests/test_api.py` mirror on the fetched
`origin/fix/stock-evidence-live-link`, after removing JavaScript slash escaping.
No agent files were edited. This frontend fix must merge before #112; neither
PR is merged by this task.

Validation: the new tests first failed for both stock route forms and a mixed
sales/stock response. After the fix, 39 focused agent API/contract tests and
12 desktop/mobile Assistant browser checks passed. TypeScript, ESLint,
formatting and production build passed. Browser coverage includes existing
unavailable-service, timeout, cancellation and retry behavior.

The new controlled-response regression selects restaurant 1, renders an
Assistant Rice card, clicks `/inventory/live`, retains restaurant 1 and requests
its ingredient/inventory endpoints. The fixture's `5000.0000` grams renders as
`5000.00` grams under the existing two-decimal display rule. Demo Mozzarella is
absent. This confirms frontend behavior, not live database/model evidence.

**Remaining paired check:** no services were listening locally on 8000/8001
at preflight. Ronish must run his updated agent with the approved backend and
this frontend, confirm their configured restaurant matches, then record actual
backend Rice quantity/unit, agent tool result/evidence URL, browser selection
and inventory row, service revisions, and unavailable/timeout observations.
Use an existing approved environment; no seed/import/migration is authorized.
Overall paired acceptance remains open until that evidence is recorded.

## October 10 continuation — PR #88

The existing branch was synchronized with `origin/main` at `f817bd7` in merge
commit `fc4c22c`. The shared Shell conflict was resolved by preserving both live
Assistant context and main's existing forecast-page labels. Commit `79c2cf5`
updates the mirrored Python `internal_href` contract in
`agents/tests/test_api.py::test_response_evidence_hrefs_match_the_frontend_contract`
to accept `/dashboard/live`, matching the frontend allowlist. This fixes the
failure [reported by Ronish](https://github.com/sushanthum616/RestroPilot/pull/88#issuecomment-6046191675).

Local TypeScript, ESLint, formatting, 342 frontend unit tests, 38 existing browser
checks, 10 paired dashboard/Assistant browser checks and the production build
passed after synchronization. Browser checks used installed Chrome with intercepted
service responses, not a live database or model. The Python allowlist was checked directly for
accepted and rejected routes; the full agent suite requires CI because agent
runtime dependencies are not installed locally. Earlier October 7 counts below
remain historical.

Ronish reports that his local backend (8000) and agent (8001) use seeded restaurant
**#1**, and offered to perform the paired check. This is service-owner readiness,
not a completed live verification. No remotely accessible service URLs, fresh
backend facts, model/tool transcript, or rendered live evidence have been supplied.
The actual paired result remains pending; the locally intercepted browser tests
must not be presented as database/model evidence.

| Required live evidence                                        | Current state                                                                                                     |
| ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Backend/agent revisions and public URL configuration          | Awaiting Ronish's run details; reported ports 8000/8001 only                                                      |
| Agent restaurant ID/timezone and matching dashboard selection | ID 1 reported by Ronish; timezone and browser selection to confirm                                                |
| Requested inclusive sales dates                               | To record during the paired run; January 15, 2026 is the repository's earlier seed example, not a new observation |
| Backend count/currency/exact revenue                          | Not collected in this continuation                                                                                |
| Model answer, actual tool calls and evidence hrefs            | Not collected in this continuation                                                                                |
| Browser rendering and link navigation                         | Controlled-response checks only so far                                                                            |
| Unavailable-backend and timeout behavior                      | Controlled browser checks exist; label future live and injected failures separately                               |

Use the existing authorized setup for the paired check. Do not seed, modify stock,
apply migrations, or change the configured database to obtain evidence. The planned
`9eaf31c8d742` → `54e79c2ab610` migration still requires separate operational approval.
Dataset inspection, mapping, import, replacement and retraining remain on hold.
PR synchronization incorporates already-merged source changes; it performs none
of those data operations. Overall Milestone #2A acceptance remains open.

## Scope and status

The frontend now supports a separate agent base URL and `/dashboard/live` evidence
links. Existing restaurant/dashboard/inventory requests remain on the normal
backend, port 8000 by default. The only agent implementation change is the sales
evidence destination, from the illustrative `/finance` view to `/dashboard/live`.
No backend sequence, endpoint, migration, database, or Milestone #2A acceptance
status is changed.

**Real teammate-service verification remains pending.** The teammate URLs and
configured restaurant are not known. Only the frontend was running during
preflight. The repository documents local defaults and an earlier synthetic
restaurant #1 demonstration; those are not evidence that a teammate service is
currently available. No local dependencies were installed or databases changed.

## Public configuration

Set these in ignored `frontend/.env.local`, substituting the supplied teammate
hosts if using a shared setup, then restart Vite:

```dotenv
VITE_DATA_MODE=demo
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_AGENT_MODE=api
VITE_AGENT_BASE_URL=http://localhost:8001/api/v1
```

The URLs above are **local defaults**, not discovered teammate addresses. Browser
`localhost` means the computer running the browser. Do not expose the currently
unauthenticated services publicly to make this work; use the team's established
access arrangement. Both services must allow the exact frontend origin through
`CORS_ALLOWED_ORIGINS`. No credentials or private connection strings belong in a
`VITE_*` setting.

The agent owner must confirm that its `RESTROPILOT_API_BASE_URL` points to the
same backend, and confirm `RESTROPILOT_RESTAURANT_ID` and `RESTROPILOT_TIMEZONE`.
The frontend sends only `question`; adding `restaurant_id` would be rejected by
the current agent contract. Dashboard selection does not alter agent scope. The
live Assistant displays that distinction and the selected dashboard restaurant.
Its response has no restaurant identity field, so the browser cannot independently
prove a scope match. Adding structured scope/date metadata needs a future agreed
agent contract, not inference from answer text.

`VITE_AGENT_MODE` inherits `VITE_DATA_MODE` only when omitted. Explicit `api` enables
the agent while the unfinished analytics retain their demo mode. An explicit
`demo` keeps the scripted Assistant. The live Assistant suggests supported sales
and saved-stock questions, not unimplemented profit or forecast questions.

## Evidence and failure behavior

- The existing strict internal-route allowlist now accepts `/dashboard/live`;
  external, protocol-relative, script, and unsupported paths still fail validation.
- Sales evidence generated by Python now targets `/dashboard/live`. Dashboard
  selection survives normal in-app navigation. Dates still require manual entry
  from the evidence label; the current href carries no date/restaurant metadata.
- Stock evidence still uses the existing `/inventory` destination. A future live
  inventory evidence-link handoff remains separate from this sales-link task.
- Normal backend deadline: **15 seconds**, unchanged. Agent browser deadline:
  **90 seconds**, allowing the agent's 30-second model calls/tool round trips while
  bounding the wait. Some long multi-tool runs can still exceed this limit.
- A manager can cancel waiting. Cancellation, timeout, failed network access,
  HTTP 429, and HTTP 503 preserve the question for explicit retry. No automatic
  query retry and no synthetic fallback. Suggested questions are preserved too.
- An HTTP 200 agent response reporting tool-level `data_unavailable` is an answer
  with no evidence cards; it is not shown as zero revenue or a successful data read.
- Cancelling the browser request does not guarantee cancellation of the synchronous
  agent graph; a retry may overlap the previous server run and receive 429.
- Backend recommendation decisions are not redirected to the agent service. The
  current live agent returns `recommendation: null` and offers no write actions.

## Automated verification

Local result: TypeScript, ESLint, Prettier, production build, **339 unit tests**,
**38 existing browser checks**, and **10 paired agent/dashboard browser checks**
passed. Browser runs used installed Chrome with the existing desktop/iPhone 13
profiles and a temporary channel override. GitHub uses its normal Playwright
Chromium installation. These results do not establish real teammate integration.

The regression tests use synthetic restaurant **#1**, America/Los_Angeles, January
15, 2026, **1 completed order / USD 27.00**, consistently across intercepted
backend and agent responses. This proves frontend routing/rendering/navigation;
it does not prove model grounding, a shared database, or current teammate uptime.

- Frontend unit tests cover independent base URLs, API/demo separation, payloads,
  route allowlisting, malformed responses, no fallback, and abort/deadline behavior.
- `npm run test:e2e:agent`: paired desktop/mobile checks cover the normal sales
  comparison and evidence navigation, unavailable backend, offline/busy/unavailable
  agent, preserved questions, cancellation, separate deadlines, and explicit retry.
- The browser timeout checks advance Playwright's clock while network responses
  remain held; real wall-clock model latency is not measured by those checks.
- The existing frontend suite continues to check demo and other live-read flows.
- Agent evidence tests assert that generated sales cards use `/dashboard/live`.
  Local agent tests require dependencies absent from this checkout's backend venv;
  the existing Agent tests GitHub workflow provides that check.

## Real teammate verification checklist — not yet executed

Obtain from the service owner (no secrets):

1. Backend URL on port 8000 and agent URL (normally port 8001).
2. Configured restaurant ID and timezone, plus an existing completed-sales date.
3. Confirmation that both services allow your frontend origin and that the agent
   tools read the same backend.

Then:

1. Configure the public frontend settings and select that restaurant in
   `/dashboard/live`. Load an explicit inclusive date range and record count,
   currency, exact revenue, dates, and timezone.
2. Navigate to Assistant in the same workspace and ask about those exact dates.
   Compare the answer and both sales evidence cards with the dashboard result.
   Follow a sales evidence link, re-enter the same dates, and confirm the values.
3. On a controlled test setup, make the backend unavailable to both browser and
   agent (coordinate with its owner; do not stop shared services). The dashboard
   should show an error, and tool failures should produce no numeric evidence.
4. Verify agent unavailability/429 and timeout paths without inventing successful
   evidence. Use controlled interception for browser failure injection when shared
   services must remain running, and label that evidence separately from live reads.
5. Restore the connection and explicitly retry. Record service revisions, selected
   scope, browser, requests, outcomes, and screenshots without credentials.

This verification is a follow-up within the same frontend integration task. It can
proceed without reordering Milestone #2A backend work.
